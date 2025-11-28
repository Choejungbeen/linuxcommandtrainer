import json
import copy
from datetime import datetime
from typing import Dict, List, Optional, Any

class VirtualFile:
    """가상 파일"""
    def __init__(self, name: str, content: str = "", permissions: str = "rw-r--r--", owner: str = "user"):
        self.name = name
        self.content = content
        self.permissions = permissions
        self.owner = owner
        self.size = len(content)
        self.created = datetime.now()
        self.modified = datetime.now()
        self.is_directory = False
    
    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'content': self.content,
            'permissions': self.permissions,
            'owner': self.owner,
            'size': self.size,
            'created': self.created.isoformat(),
            'modified': self.modified.isoformat(),
            'is_directory': self.is_directory
        }


class VirtualDirectory:
    """가상 디렉토리"""
    def __init__(self, name: str, permissions: str = "rwxr-xr-x", owner: str = "user"):
        self.name = name
        self.permissions = permissions
        self.owner = owner
        self.children: Dict[str, Any] = {}
        self.created = datetime.now()
        self.modified = datetime.now()
        self.is_directory = True
    
    def add_child(self, name: str, child: Any):
        """자식 추가"""
        self.children[name] = child
        self.modified = datetime.now()
    
    def remove_child(self, name: str) -> bool:
        """자식 제거"""
        if name in self.children:
            del self.children[name]
            self.modified = datetime.now()
            return True
        return False
    
    def get_child(self, name: str) -> Optional[Any]:
        """자식 가져오기"""
        return self.children.get(name)
    
    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'permissions': self.permissions,
            'owner': self.owner,
            'created': self.created.isoformat(),
            'modified': self.modified.isoformat(),
            'is_directory': self.is_directory,
            'children': {k: v.to_dict() for k, v in self.children.items()}
        }


class VirtualFileSystem:
    """가상 파일시스템"""
    
    def __init__(self, initial_state: Optional[Dict] = None):
        self.root = VirtualDirectory("/")
        self.current_path = "/"
        self.user = "student"
        self.hostname = "linux-trainer"
        
        # 기본 디렉토리 구조 생성
        if initial_state:
            self._load_state(initial_state)
        else:
            self._create_default_structure()
    
    def _create_default_structure(self):
        """기본 디렉토리 구조 생성"""
        # 기본 디렉토리들
        for dir_name in ['home', 'tmp', 'var', 'etc', 'usr', 'bin']:
            self.mkdir(f"/{dir_name}")
        
        # /home/student 생성
        self.mkdir("/home/student")
        self.current_path = "/home/student"
        
        # 예제 파일들
        self._create_file("/home/student/readme.txt", "Welcome to Linux Command Trainer!\n")
        self._create_file("/home/student/.bashrc", "# Bash configuration\n")
        
        # /tmp에 샘플 파일들
        self._create_file("/tmp/test.txt", "test content\n")
        self._create_file("/tmp/sample.log", "2024-01-01 System started\n")
    
    def _load_state(self, state: Dict):
        """저장된 상태 로드"""
        if 'filesystem' in state:
            self._load_directory(self.root, state['filesystem'])
        if 'current_path' in state:
            self.current_path = state['current_path']
    
    def _load_directory(self, directory: VirtualDirectory, data: Dict):
        """디렉토리 재귀적 로드"""
        if 'children' in data:
            for name, child_data in data['children'].items():
                if child_data.get('is_directory'):
                    child = VirtualDirectory(name)
                    child.permissions = child_data.get('permissions', 'rwxr-xr-x')
                    child.owner = child_data.get('owner', 'user')
                    directory.add_child(name, child)
                    self._load_directory(child, child_data)
                else:
                    child = VirtualFile(
                        name,
                        child_data.get('content', ''),
                        child_data.get('permissions', 'rw-r--r--'),
                        child_data.get('owner', 'user')
                    )
                    directory.add_child(name, child)
    
    def get_state(self) -> Dict:
        """현재 상태 저장"""
        return {
            'filesystem': self.root.to_dict(),
            'current_path': self.current_path,
            'user': self.user
        }
    
    def _resolve_path(self, path: str) -> str:
        """상대 경로를 절대 경로로 변환"""
        if not path or path == ".":
            return self.current_path
        
        if path.startswith("/"):
            absolute = path
        else:
            absolute = f"{self.current_path}/{path}" if self.current_path != "/" else f"/{path}"
        
        # 경로 정규화
        parts = []
        for part in absolute.split("/"):
            if part == "" or part == ".":
                continue
            elif part == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(part)
        
        return "/" + "/".join(parts) if parts else "/"
    
    def _get_node(self, path: str) -> Optional[Any]:
        """경로에 해당하는 노드 가져오기"""
        path = self._resolve_path(path)
        
        if path == "/":
            return self.root
        
        parts = [p for p in path.split("/") if p]
        current = self.root
        
        for part in parts:
            if not isinstance(current, VirtualDirectory):
                return None
            current = current.get_child(part)
            if current is None:
                return None
        
        return current
    
    def _get_parent_and_name(self, path: str) -> tuple:
        """부모 디렉토리와 이름 반환"""
        path = self._resolve_path(path)
        if path == "/":
            return None, "/"
        
        parts = [p for p in path.split("/") if p]
        name = parts[-1]
        parent_path = "/" + "/".join(parts[:-1]) if len(parts) > 1 else "/"
        parent = self._get_node(parent_path)
        
        return parent, name
    
    def pwd(self) -> str:
        """현재 디렉토리 반환"""
        return self.current_path
    
    def cd(self, path: str = None) -> tuple[bool, str]:
        """디렉토리 변경"""
        if path is None or path == "~":
            path = "/home/student"
        
        resolved = self._resolve_path(path)
        node = self._get_node(resolved)
        
        if node is None:
            return False, f"cd: {path}: No such file or directory"
        
        if not isinstance(node, VirtualDirectory):
            return False, f"cd: {path}: Not a directory"
        
        self.current_path = resolved
        return True, ""
    
    def ls(self, path: str = ".", show_all: bool = False, long_format: bool = False) -> tuple[bool, str]:
        """파일 목록 출력"""
        node = self._get_node(path)
        
        if node is None:
            return False, f"ls: cannot access '{path}': No such file or directory"
        
        if isinstance(node, VirtualFile):
            if long_format:
                return True, f"{node.permissions} {node.owner} {node.size:8d} {node.name}"
            return True, node.name
        
        items = []
        for name, child in sorted(node.children.items()):
            if not show_all and name.startswith("."):
                continue
            
            if long_format:
                prefix = "d" if child.is_directory else "-"
                size = 4096 if child.is_directory else getattr(child, 'size', 0)
                items.append(f"{prefix}{child.permissions} {child.owner} {size:8d} {name}")
            else:
                items.append(name)
        
        return True, "\n".join(items) if items else ""
    
    def mkdir(self, path: str) -> tuple[bool, str]:
        """디렉토리 생성"""
        parent, name = self._get_parent_and_name(path)
        
        if parent is None:
            return False, f"mkdir: cannot create directory '{path}': Invalid path"
        
        if not isinstance(parent, VirtualDirectory):
            return False, f"mkdir: cannot create directory '{path}': Not a directory"
        
        if parent.get_child(name):
            return False, f"mkdir: cannot create directory '{path}': File exists"
        
        new_dir = VirtualDirectory(name)
        parent.add_child(name, new_dir)
        return True, ""
    
    def _create_file(self, path: str, content: str = "") -> tuple[bool, str]:
        """파일 생성 (내부용)"""
        parent, name = self._get_parent_and_name(path)
        
        if parent is None or not isinstance(parent, VirtualDirectory):
            return False, f"cannot create file '{path}': Invalid path"
        
        new_file = VirtualFile(name, content)
        parent.add_child(name, new_file)
        return True, ""
    
    def touch(self, path: str) -> tuple[bool, str]:
        """파일 생성 또는 타임스탬프 갱신"""
        node = self._get_node(path)
        
        if node:
            # 파일이 존재하면 수정 시간만 갱신
            node.modified = datetime.now()
            return True, ""
        
        return self._create_file(path)
    
    def rm(self, path: str, recursive: bool = False, force: bool = False) -> tuple[bool, str]:
        """파일/디렉토리 삭제"""
        node = self._get_node(path)
        
        if node is None:
            if force:
                return True, ""
            return False, f"rm: cannot remove '{path}': No such file or directory"
        
        if isinstance(node, VirtualDirectory) and not recursive:
            return False, f"rm: cannot remove '{path}': Is a directory"
        
        if isinstance(node, VirtualDirectory) and node.children and not force:
            return False, f"rm: cannot remove '{path}': Directory not empty"
        
        parent, name = self._get_parent_and_name(path)
        if parent and isinstance(parent, VirtualDirectory):
            parent.remove_child(name)
            return True, ""
        
        return False, f"rm: cannot remove '{path}'"
    
    def cat(self, path: str) -> tuple[bool, str]:
        """파일 내용 출력"""
        node = self._get_node(path)
        
        if node is None:
            return False, f"cat: {path}: No such file or directory"
        
        if isinstance(node, VirtualDirectory):
            return False, f"cat: {path}: Is a directory"
        
        return True, node.content
    
    def echo(self, text: str, append: bool = False, file_path: str = None) -> tuple[bool, str]:
        """텍스트 출력 또는 파일에 쓰기"""
        if file_path:
            node = self._get_node(file_path)
            if node and isinstance(node, VirtualDirectory):
                return False, f"echo: {file_path}: Is a directory"
            
            if node and isinstance(node, VirtualFile):
                if append:
                    node.content += text + "\n"
                else:
                    node.content = text + "\n"
                node.modified = datetime.now()
                node.size = len(node.content)
                return True, ""
            else:
                # 파일 생성
                return self._create_file(file_path, text + "\n")
        
        return True, text
    
    def cp(self, source: str, dest: str) -> tuple[bool, str]:
        """파일/디렉토리 복사"""
        src_node = self._get_node(source)
        
        if src_node is None:
            return False, f"cp: cannot stat '{source}': No such file or directory"
        
        if isinstance(src_node, VirtualDirectory):
            return False, f"cp: -r not specified; omitting directory '{source}'"
        
        # 복사본 생성
        dest_parent, dest_name = self._get_parent_and_name(dest)
        
        if dest_parent is None or not isinstance(dest_parent, VirtualDirectory):
            return False, f"cp: cannot create '{dest}': Invalid path"
        
        new_file = VirtualFile(
            dest_name,
            src_node.content,
            src_node.permissions,
            src_node.owner
        )
        dest_parent.add_child(dest_name, new_file)
        return True, ""
    
    def mv(self, source: str, dest: str) -> tuple[bool, str]:
        """파일/디렉토리 이동 또는 이름 변경"""
        src_node = self._get_node(source)
        
        if src_node is None:
            return False, f"mv: cannot stat '{source}': No such file or directory"
        
        # 먼저 복사
        if isinstance(src_node, VirtualFile):
            success, msg = self.cp(source, dest)
            if not success:
                return False, msg
        else:
            dest_parent, dest_name = self._get_parent_and_name(dest)
            if dest_parent is None or not isinstance(dest_parent, VirtualDirectory):
                return False, f"mv: cannot move '{source}' to '{dest}': Invalid path"
            dest_parent.add_child(dest_name, copy.deepcopy(src_node))
        
        # 원본 삭제
        success, msg = self.rm(source, recursive=True, force=True)
        if not success:
            return False, msg
        
        return True, ""
    
    def find(self, path: str = ".", name_pattern: str = None) -> tuple[bool, str]:
        """파일 검색"""
        node = self._get_node(path)
        
        if node is None:
            return False, f"find: '{path}': No such file or directory"
        
        results = []
        
        def search(current_node, current_path):
            if isinstance(current_node, VirtualDirectory):
                if name_pattern is None or name_pattern in current_node.name:
                    results.append(current_path)
                for name, child in current_node.children.items():
                    child_path = f"{current_path}/{name}" if current_path != "/" else f"/{name}"
                    search(child, child_path)
            else:
                if name_pattern is None or name_pattern in current_node.name:
                    results.append(current_path)
        
        resolved_path = self._resolve_path(path)
        search(node, resolved_path)
        
        return True, "\n".join(results) if results else ""
    
    def grep(self, pattern: str, file_path: str) -> tuple[bool, str]:
        """파일에서 패턴 검색"""
        node = self._get_node(file_path)
        
        if node is None:
            return False, f"grep: {file_path}: No such file or directory"
        
        if isinstance(node, VirtualDirectory):
            return False, f"grep: {file_path}: Is a directory"
        
        matching_lines = [line for line in node.content.split('\n') if pattern in line]
        return True, "\n".join(matching_lines)
    
    def chmod(self, permissions: str, path: str) -> tuple[bool, str]:
        """권한 변경"""
        node = self._get_node(path)
        
        if node is None:
            return False, f"chmod: cannot access '{path}': No such file or directory"
        
        # 간단한 권한 체크 (실제로는 더 복잡)
        if len(permissions) == 9 or len(permissions) == 10:
            node.permissions = permissions
            return True, ""
        
        return False, f"chmod: invalid mode: '{permissions}'"
