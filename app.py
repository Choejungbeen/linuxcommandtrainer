from flask import Flask, request, jsonify, session
from flask_cors import CORS
from flask_jwt_extended import (
    JWTManager, create_access_token, jwt_required, 
    get_jwt_identity, get_jwt
)
from datetime import datetime, timedelta
from functools import wraps
import json
import os

from models import db, User, Question, Score, UserProgress, LeaderboardCache
from simulator.filesystem import VirtualFileSystem
from simulator.commands import CommandExecutor

app = Flask(__name__)

# 설정
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///linux_trainer.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'jwt-secret-key-change-in-production')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=24)

# 확장 초기화
db.init_app(app)
CORS(app, resources={
    r"/api/*": {
        "origins": "*",
        "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization"]
    }
})
jwt = JWTManager(app)
# JWT 에러 핸들러 추가
@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    print("JWT expired!")
    return jsonify({'error': 'Token has expired'}), 401

@jwt.invalid_token_loader
def invalid_token_callback(error):
    print(f"Invalid token: {error}")
    return jsonify({'error': 'Invalid token'}), 422

@jwt.unauthorized_loader
def unauthorized_callback(error):
    print(f"Unauthorized: {error}")
    return jsonify({'error': 'Missing authorization header'}), 401
# 세션 저장소 (실제 프로덕션에서는 Redis 등 사용)
user_sessions = {}


# 관리자 권한 확인 데코레이터
def admin_required(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        current_user_id = get_jwt_identity()
        user = User.query.get(current_user_id)
        if not user or not user.is_admin:
            return jsonify({'error': 'Admin access required'}), 403
        return fn(*args, **kwargs)
    return wrapper


# ==================== 인증 API ====================

@app.route('/api/auth/register', methods=['POST'])
def register():
    """회원가입"""
    data = request.get_json()
    
    # 필수 필드 검증
    required_fields = ['username', 'password', 'student_id', 'name']
    if not all(field in data for field in required_fields):
        return jsonify({'error': 'Missing required fields'}), 400
    
    # 중복 체크
    if User.query.filter_by(username=data['username']).first():
        return jsonify({'error': 'Username already exists'}), 409
    
    if User.query.filter_by(student_id=data['student_id']).first():
        return jsonify({'error': 'Student ID already exists'}), 409
    
    # 사용자 생성
    user = User(
        username=data['username'],
        student_id=data['student_id'],
        name=data['name'],
        is_admin=data.get('is_admin', False)
    )
    user.set_password(data['password'])
    
    db.session.add(user)
    db.session.flush()  # ✅ 추가: user.id를 생성하기 위해
    # 리더보드 캐시 초기화
    leaderboard = LeaderboardCache(user_id=user.id)
    db.session.add(leaderboard)
    
    db.session.commit()
    
    return jsonify({
        'message': 'User registered successfully',
        'user': user.to_dict()
    }), 201


@app.route('/api/auth/login', methods=['POST'])
def login():
    """로그인"""
    data = request.get_json()
    
    if not data.get('username') or not data.get('password'):
        return jsonify({'error': 'Missing username or password'}), 400
    
    user = User.query.filter_by(username=data['username']).first()
    
    if not user or not user.check_password(data['password']):
        return jsonify({'error': 'Invalid credentials'}), 401
    
    # 마지막 로그인 시간 업데이트
    user.last_login = datetime.utcnow()
    db.session.commit()
    
    # JWT 토큰 생성
    access_token = create_access_token(
        identity=user.id,
        additional_claims={'is_admin': user.is_admin}
    )
    
    return jsonify({
        'access_token': access_token,
        'user': user.to_dict()
    }), 200


@app.route('/api/auth/me', methods=['GET'])
@jwt_required()
def get_current_user():
    """현재 사용자 정보"""
    current_user_id = get_jwt_identity()
    user = User.query.get(current_user_id)
    
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    return jsonify({'user': user.to_dict()}), 200


# ==================== 터미널 시뮬레이터 API ====================

@app.route('/api/terminal/init', methods=['POST'])
@jwt_required()
def init_terminal():
    """터미널 세션 초기화"""
    current_user_id = get_jwt_identity()
    data = request.get_json()
    question_id = data.get('question_id')
    
    # 문제 로드
    question = None
    initial_state = None
    
    if question_id:
        question = Question.query.get(question_id)
        if not question:
            return jsonify({'error': 'Question not found'}), 404
        initial_state = json.loads(question.initial_state) if question.initial_state else None
    
    # 파일시스템 및 실행기 초기화
    fs = VirtualFileSystem(initial_state)
    executor = CommandExecutor(fs)
    
    # 세션 저장
    session_key = f"{current_user_id}_{question_id if question_id else 'practice'}"
    user_sessions[session_key] = {
        'filesystem': fs,
        'executor': executor,
        'start_time': datetime.utcnow(),
        'question_id': question_id
    }
    
    return jsonify({
        'session_key': session_key,
        'prompt': executor._get_prompt(),
        'cwd': fs.current_path,
        'question': question.to_dict() if question else None
    }), 200


@app.route('/api/terminal/execute', methods=['POST'])
@jwt_required()
def execute_command():
    """명령어 실행"""
    current_user_id = get_jwt_identity()
    data = request.get_json()
    
    session_key = data.get('session_key')
    command = data.get('command', '').strip()
    
    if not session_key or session_key not in user_sessions:
        return jsonify({'error': 'Invalid session'}), 400
    
    session_data = user_sessions[session_key]
    executor = session_data['executor']
    
    # 명령어 실행
    result = executor.execute(command)
    
    # 세션 상태 업데이트
    session_data['last_command'] = datetime.utcnow()
    
    return jsonify(result), 200


@app.route('/api/terminal/submit', methods=['POST'])
@jwt_required()
def submit_solution():
    """문제 제출 및 검증"""
    current_user_id = get_jwt_identity()
    data = request.get_json()
    
    session_key = data.get('session_key')
    
    if not session_key or session_key not in user_sessions:
        return jsonify({'error': 'Invalid session'}), 400
    
    session_data = user_sessions[session_key]
    question_id = session_data.get('question_id')
    
    if not question_id:
        return jsonify({'error': 'No question associated with this session'}), 400
    
    question = Question.query.get(question_id)
    if not question:
        return jsonify({'error': 'Question not found'}), 404
    
    # 검증
    executor = session_data['executor']
    fs = session_data['filesystem']
    
    validation_result = validate_solution(question, executor, fs)
    
    if validation_result['passed']:
        # 점수 계산
        time_taken = (datetime.utcnow() - session_data['start_time']).seconds
        points = calculate_points(question, executor.command_count, time_taken)
        
        # 점수 저장
        score = Score(
            user_id=current_user_id,
            question_id=question_id,
            points_earned=points,
            commands_used=json.dumps(executor.get_history()),
            time_taken=time_taken,
            attempts=1
        )
        db.session.add(score)
        
        # 진행도 업데이트
        progress = UserProgress.query.filter_by(
            user_id=current_user_id,
            question_id=question_id
        ).first()
        
        if progress:
            progress.status = 'completed'
            progress.attempts += 1
            progress.last_attempt = datetime.utcnow()
        else:
            progress = UserProgress(
                user_id=current_user_id,
                question_id=question_id,
                status='completed',
                attempts=1
            )
            db.session.add(progress)
        
        # 리더보드 업데이트
        update_leaderboard(current_user_id, points)
        
        db.session.commit()
        
        return jsonify({
            'passed': True,
            'points': points,
            'message': 'Congratulations! Solution accepted.',
            'details': validation_result.get('details', {})
        }), 200
    else:
        return jsonify({
            'passed': False,
            'message': validation_result.get('message', 'Solution incorrect'),
            'hint': question.hint if question.hint else None
        }), 200


def validate_solution(question: Question, executor: CommandExecutor, fs: VirtualFileSystem) -> dict:
    """솔루션 검증"""
    validation_type = question.validation_type
    
    if validation_type == 'exact':
        # 정확한 명령어 매칭
        expected = json.loads(question.expected_commands)
        history = executor.get_history()
        
        # 명령어가 정확히 일치하는지 확인
        if history == expected:
            return {'passed': True}
        
        # 순서는 다르지만 모든 명령어가 포함되어 있는지 확인
        if set(history) == set(expected):
            return {'passed': True, 'details': {'note': 'Commands match but order differs'}}
        
        return {
            'passed': False,
            'message': 'Commands do not match expected solution'
        }
    
    elif validation_type == 'pattern':
        # 패턴 매칭 (정규식)
        expected_patterns = json.loads(question.expected_commands)
        history = executor.get_history()
        
        import re
        for pattern in expected_patterns:
            if not any(re.match(pattern, cmd) for cmd in history):
                return {
                    'passed': False,
                    'message': f'Required command pattern not found: {pattern}'
                }
        
        return {'passed': True}
    
    elif validation_type == 'state':
        # 최종 파일시스템 상태 검증
        expected_state = json.loads(question.expected_output)
        current_state = fs.get_state()
        
        # 상태 비교 로직 (단순 버전)
        if compare_states(expected_state, current_state):
            return {'passed': True}
        
        return {
            'passed': False,
            'message': 'Final filesystem state does not match expected result'
        }
    
    return {'passed': False, 'message': 'Unknown validation type'}


def compare_states(expected: dict, actual: dict) -> bool:
    """파일시스템 상태 비교"""
    # 간단한 비교 (실제로는 더 정교하게)
    return json.dumps(expected, sort_keys=True) == json.dumps(actual, sort_keys=True)


def calculate_points(question: Question, commands_used: int, time_taken: int) -> int:
    """점수 계산"""
    base_points = question.points
    
    # 명령어 효율성 보너스 (적은 명령어 사용)
    efficiency_bonus = max(0, 10 - commands_used) if commands_used < 10 else 0
    
    # 시간 보너스 (빠른 해결)
    time_bonus = max(0, 20 - (time_taken // 30)) if time_taken < 600 else 0
    
    total = base_points + efficiency_bonus + time_bonus
    return max(total, base_points)  # 최소한 기본 점수는 보장


def update_leaderboard(user_id: int, points: int):
    """리더보드 업데이트"""
    leaderboard = LeaderboardCache.query.filter_by(user_id=user_id).first()
    
    if leaderboard:
        leaderboard.total_points += points
        leaderboard.questions_solved += 1
        leaderboard.last_updated = datetime.utcnow()
    else:
        leaderboard = LeaderboardCache(
            user_id=user_id,
            total_points=points,
            questions_solved=1
        )
        db.session.add(leaderboard)
    
    # 랭크 재계산 (모든 사용자)
    all_leaders = LeaderboardCache.query.order_by(
        LeaderboardCache.total_points.desc()
    ).all()
    
    for idx, leader in enumerate(all_leaders, 1):
        leader.rank = idx


# ==================== 문제 관리 API ====================

@app.route('/api/questions', methods=['GET'])
@jwt_required()
def get_questions():
    """문제 목록 조회"""
    difficulty = request.args.get('difficulty')
    category = request.args.get('category')
    
    query = Question.query.filter_by(is_active=True)
    
    if difficulty:
        query = query.filter_by(difficulty=difficulty)
    if category:
        query = query.filter_by(category=category)
    
    questions = query.all()
    
    return jsonify({
        'questions': [q.to_dict() for q in questions]
    }), 200


@app.route('/api/questions/random', methods=['GET'])
@jwt_required()
def get_random_question():
    """랜덤 문제 가져오기"""
    import random
    
    questions = Question.query.filter_by(is_active=True).all()
    
    if not questions:
        return jsonify({'error': 'No questions available'}), 404
    
    question = random.choice(questions)
    
    return jsonify({'question': question.to_dict()}), 200


@app.route('/api/questions', methods=['POST'])
@admin_required
def create_question():
    """문제 생성 (관리자)"""
    current_user_id = get_jwt_identity()
    data = request.get_json()
    
    required_fields = ['title', 'description', 'difficulty', 'category', 'expected_commands']
    if not all(field in data for field in required_fields):
        return jsonify({'error': 'Missing required fields'}), 400
    
    question = Question(
        title=data['title'],
        description=data['description'],
        difficulty=data['difficulty'],
        category=data['category'],
        initial_state=json.dumps(data.get('initial_state', {})),
        expected_commands=json.dumps(data['expected_commands']),
        validation_type=data.get('validation_type', 'exact'),
        expected_output=json.dumps(data.get('expected_output')) if data.get('expected_output') else None,
        points=data.get('points', 10),
        hint=data.get('hint'),
        created_by=current_user_id
    )
    
    db.session.add(question)
    db.session.commit()
    
    return jsonify({
        'message': 'Question created successfully',
        'question': question.to_dict()
    }), 201


@app.route('/api/questions/<int:question_id>', methods=['PUT'])
@admin_required
def update_question(question_id):
    """문제 수정 (관리자)"""
    question = Question.query.get(question_id)
    
    if not question:
        return jsonify({'error': 'Question not found'}), 404
    
    data = request.get_json()
    
    # 업데이트 가능한 필드들
    updateable_fields = [
        'title', 'description', 'difficulty', 'category',
        'initial_state', 'expected_commands', 'validation_type',
        'expected_output', 'points', 'hint', 'is_active'
    ]
    
    for field in updateable_fields:
        if field in data:
            if field in ['initial_state', 'expected_commands', 'expected_output']:
                setattr(question, field, json.dumps(data[field]))
            else:
                setattr(question, field, data[field])
    
    db.session.commit()
    
    return jsonify({
        'message': 'Question updated successfully',
        'question': question.to_dict()
    }), 200


@app.route('/api/questions/<int:question_id>', methods=['DELETE'])
@admin_required
def delete_question(question_id):
    """문제 삭제 (관리자)"""
    question = Question.query.get(question_id)
    
    if not question:
        return jsonify({'error': 'Question not found'}), 404
    
    # 소프트 삭제
    question.is_active = False
    db.session.commit()
    
    return jsonify({'message': 'Question deleted successfully'}), 200


# ==================== 리더보드 API ====================

@app.route('/api/leaderboard', methods=['GET'])
@jwt_required()
def get_leaderboard():
    """리더보드 조회"""
    limit = request.args.get('limit', 100, type=int)
    
    leaderboard = LeaderboardCache.query.order_by(
        LeaderboardCache.rank.asc()
    ).limit(limit).all()
    
    return jsonify({
        'leaderboard': [entry.to_dict() for entry in leaderboard]
    }), 200


@app.route('/api/leaderboard/me', methods=['GET'])
@jwt_required()
def get_my_rank():
    """내 순위 조회"""
    current_user_id = get_jwt_identity()
    
    my_entry = LeaderboardCache.query.filter_by(user_id=current_user_id).first()
    
    if not my_entry:
        return jsonify({
            'rank': None,
            'total_points': 0,
            'questions_solved': 0
        }), 200
    
    return jsonify(my_entry.to_dict()), 200


# ==================== 통계 API ====================

@app.route('/api/stats/user', methods=['GET'])
@jwt_required()
def get_user_stats():
    """사용자 통계"""
    current_user_id = get_jwt_identity()
    
    total_score = db.session.query(db.func.sum(Score.points_earned))\
        .filter_by(user_id=current_user_id).scalar() or 0
    
    questions_solved = Score.query.filter_by(user_id=current_user_id)\
        .distinct(Score.question_id).count()
    
    recent_scores = Score.query.filter_by(user_id=current_user_id)\
        .order_by(Score.completed_at.desc()).limit(10).all()
    
    return jsonify({
        'total_score': total_score,
        'questions_solved': questions_solved,
        'recent_scores': [s.to_dict() for s in recent_scores]
    }), 200


# ==================== 관리자 API ====================

@app.route('/api/admin/users', methods=['GET'])
@admin_required
def get_all_users():
    """모든 사용자 조회 (관리자)"""
    users = User.query.all()
    return jsonify({
        'users': [u.to_dict() for u in users]
    }), 200


@app.route('/api/admin/stats', methods=['GET'])
@admin_required
def get_admin_stats():
    """전체 통계 (관리자)"""
    total_users = User.query.count()
    total_questions = Question.query.filter_by(is_active=True).count()
    total_submissions = Score.query.count()
    
    return jsonify({
        'total_users': total_users,
        'total_questions': total_questions,
        'total_submissions': total_submissions
    }), 200


# ==================== 데이터베이스 초기화 ====================

@app.cli.command()
def init_db():
    """데이터베이스 초기화"""
    db.create_all()
    print("Database initialized!")


@app.cli.command()
def seed_db():
    """샘플 데이터 추가"""
    # 관리자 계정 생성
    admin = User(
        username='admin',
        student_id='ADMIN001',
        name='Administrator',
        is_admin=True
    )
    admin.set_password('admin123')
    db.session.add(admin)
    
    # 샘플 문제들 추가
    questions_data = [
        {
            'title': '디렉토리 생성하기',
            'description': 'projects라는 이름의 디렉토리를 생성하세요.',
            'difficulty': 'easy',
            'category': 'directory',
            'expected_commands': ['mkdir projects'],
            'validation_type': 'pattern',
            'points': 10
        },
        {
            'title': '파일 복사하기',
            'description': 'readme.txt 파일을 backup.txt로 복사하세요.',
            'difficulty': 'easy',
            'category': 'file',
            'expected_commands': ['cp readme.txt backup.txt'],
            'validation_type': 'pattern',
            'points': 15
        },
        {
            'title': '텍스트 파일 생성하기',
            'description': '"Hello Linux"라는 내용을 담은 hello.txt 파일을 생성하세요.',
            'difficulty': 'medium',
            'category': 'file',
            'expected_commands': ['echo Hello Linux > hello.txt'],
            'validation_type': 'state',
            'points': 20
        }
    ]
    
    for q_data in questions_data:
        question = Question(
            title=q_data['title'],
            description=q_data['description'],
            difficulty=q_data['difficulty'],
            category=q_data['category'],
            initial_state=json.dumps({}),
            expected_commands=json.dumps(q_data['expected_commands']),
            validation_type=q_data['validation_type'],
            points=q_data['points'],
            created_by=admin.id
        )
        db.session.add(question)
    
    db.session.commit()
    print("Sample data added!")


if __name__ == '__main__':
    import logging
    logging.basicConfig(level=logging.DEBUG)
    app.run(debug=True, host='0.0.0.0', port=5000)
