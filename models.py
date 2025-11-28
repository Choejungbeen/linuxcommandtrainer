from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json

db = SQLAlchemy()

class User(db.Model):
    """사용자 모델"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    student_id = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    # 관계
    scores = db.relationship('Score', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    progress = db.relationship('UserProgress', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    
    def set_password(self, password):
        """비밀번호 해싱"""
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        """비밀번호 검증"""
        return check_password_hash(self.password_hash, password)
    
    def to_dict(self):
        """딕셔너리 변환"""
        return {
            'id': self.id,
            'username': self.username,
            'student_id': self.student_id,
            'name': self.name,
            'is_admin': self.is_admin,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_login': self.last_login.isoformat() if self.last_login else None
        }


class Question(db.Model):
    """문제 모델"""
    __tablename__ = 'questions'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    difficulty = db.Column(db.String(20), nullable=False)  # easy, medium, hard
    category = db.Column(db.String(50), nullable=False)  # file, directory, process, etc.
    initial_state = db.Column(db.Text, nullable=False)  # JSON: 초기 파일시스템 상태
    expected_commands = db.Column(db.Text, nullable=False)  # JSON: 정답 명령어 패턴들
    validation_type = db.Column(db.String(20), default='exact')  # exact, pattern, state
    expected_output = db.Column(db.Text)  # 예상 출력 또는 최종 상태
    points = db.Column(db.Integer, default=10)
    hint = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    is_active = db.Column(db.Boolean, default=True)
    
    def to_dict(self):
        """딕셔너리 변환"""
        return {
            'id': self.id,
            'title': self.title,
            'description': self.description,
            'difficulty': self.difficulty,
            'category': self.category,
            'initial_state': json.loads(self.initial_state) if self.initial_state else {},
            'expected_commands': json.loads(self.expected_commands) if self.expected_commands else [],
            'validation_type': self.validation_type,
            'points': self.points,
            'hint': self.hint,
            'is_active': self.is_active
        }


class Score(db.Model):
    """점수 기록 모델"""
    __tablename__ = 'scores'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    points_earned = db.Column(db.Integer, nullable=False)
    commands_used = db.Column(db.Text)  # JSON: 사용한 명령어 리스트
    time_taken = db.Column(db.Integer)  # 소요 시간 (초)
    attempts = db.Column(db.Integer, default=1)
    completed_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    # 관계
    question = db.relationship('Question', backref='scores')
    
    def to_dict(self):
        """딕셔너리 변환"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'question_id': self.question_id,
            'points_earned': self.points_earned,
            'commands_used': json.loads(self.commands_used) if self.commands_used else [],
            'time_taken': self.time_taken,
            'attempts': self.attempts,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }


class UserProgress(db.Model):
    """사용자 진행도 모델"""
    __tablename__ = 'user_progress'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    status = db.Column(db.String(20), default='in_progress')  # in_progress, completed, failed
    attempts = db.Column(db.Integer, default=0)
    last_attempt = db.Column(db.DateTime, default=datetime.utcnow)
    session_state = db.Column(db.Text)  # JSON: 현재 세션 상태 저장
    
    # 유니크 제약
    __table_args__ = (db.UniqueConstraint('user_id', 'question_id', name='_user_question_uc'),)
    
    # 관계
    question = db.relationship('Question', backref='progress')
    
    def to_dict(self):
        """딕셔너리 변환"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'question_id': self.question_id,
            'status': self.status,
            'attempts': self.attempts,
            'last_attempt': self.last_attempt.isoformat() if self.last_attempt else None,
            'session_state': json.loads(self.session_state) if self.session_state else None
        }


class LeaderboardCache(db.Model):
    """리더보드 캐시 (성능 최적화)"""
    __tablename__ = 'leaderboard_cache'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True, index=True)
    total_points = db.Column(db.Integer, default=0, index=True)
    questions_solved = db.Column(db.Integer, default=0)
    rank = db.Column(db.Integer, index=True)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow)
    
    # 관계
    user = db.relationship('User', backref='leaderboard')
    
    def to_dict(self):
        """딕셔너리 변환"""
        return {
            'user_id': self.user_id,
            'username': self.user.username,
            'name': self.user.name,
            'student_id': self.user.student_id,
            'total_points': self.total_points,
            'questions_solved': self.questions_solved,
            'rank': self.rank,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }
