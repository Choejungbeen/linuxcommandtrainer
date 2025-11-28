import re
import shlex
from typing import Dict, List, Tuple
from .filesystem import VirtualFileSystem

# 화이트리스트: 안전한 명령어만 허용
ALLOWED_COMMANDS = {
    'ls', 'cd', 'pwd', 'mkdir', 'rmdir', 'rm', 'touch', 'cat', 'echo',
    'cp', 'mv', 'find', 'grep', 'chmod', 'chown', 'head', 'tail',
    'wc', 'sort', 'uniq', 'clear', 'help', 'man'
}

# 위험한 명령어 블랙리스트
DANGEROUS_COMMANDS = {
    'dd', 'mkfs', 'fdisk', 'parted', 'kill', 'killall', 'pkill',
    'shutdown', 'reboot', 'init', 'systemctl', 'service',
    'iptables', 'nc', 'netcat', 'nmap', 'wget', 'curl',
    'sudo', 'su', 'passwd', 'useradd', 'userdel', 'groupadd'
}


class CommandExecutor:
    """명령어 실행 엔진"""
    
    def __init__(self, filesystem: VirtualFileSystem):
        self.fs = filesystem
        self.history: List[str] = []
        self.command_count = 0
    
    def execute(self, command_line: str) -> Dict:
        """명령어 실행"""
        command_line = command_line.strip()
        
        if not command_line:
            return {
                'success': True,
                'output': '',
                'error': '',
                'prompt': self._get_prompt()
            }
        
        # 히스토리에 추가
        self.history.append(command_line)
        self.command_count += 1
        
        try:
            # 명령어 파싱
            parts = shlex.split(command_line)
            if not parts:
                return self._make_response(True, '', '')
            
            command = parts[0]
            args = parts[1:]
            
            # 보안 검사
            if command in DANGEROUS_COMMANDS:
                return self._make_response(
                    False,
                    '',
                    f"Permission denied: '{command}' is not allowed in this environment"
                )
            
            if command not in ALLOWED_COMMANDS:
                return self._make_response(
                    False,
                    '',
                    f"bash: {command}: command not found"
                )
            
            # 명령어 실행
            result = self._execute_command(command, args)
            return result
            
        except ValueError as e:
            return self._make_response(False, '', f"bash: {str(e)}")
        except Exception as e:
            return self._make_response(False, '', f"Error: {str(e)}")
    
    def _make_response(self, success: bool, output: str, error: str) -> Dict:
        """응답 생성"""
        return {
            'success': success,
            'output': output,
            'error': error,
            'prompt': self._get_prompt(),
            'cwd': self.fs.current_path
        }
    
    def _get_prompt(self) -> str:
        """프롬프트 생성"""
        user = self.fs.user
        hostname = self.fs.hostname
        cwd = self.fs.current_path
        
        # 홈 디렉토리는 ~로 표시
        if cwd.startswith('/home/student'):
            cwd = cwd.replace('/home/student', '~')
        
        return f"{user}@{hostname}:{cwd}$ "
    
    def _execute_command(self, command: str, args: List[str]) -> Dict:
        """개별 명령어 실행"""
        
        # ls
        if command == 'ls':
            return self._cmd_ls(args)
        
        # cd
        elif command == 'cd':
            return self._cmd_cd(args)
        
        # pwd
        elif command == 'pwd':
            return self._cmd_pwd(args)
        
        # mkdir
        elif command == 'mkdir':
            return self._cmd_mkdir(args)
        
        # rmdir
        elif command == 'rmdir':
            return self._cmd_rmdir(args)
        
        # rm
        elif command == 'rm':
            return self._cmd_rm(args)
        
        # touch
        elif command == 'touch':
            return self._cmd_touch(args)
        
        # cat
        elif command == 'cat':
            return self._cmd_cat(args)
        
        # echo
        elif command == 'echo':
            return self._cmd_echo(args)
        
        # cp
        elif command == 'cp':
            return self._cmd_cp(args)
        
        # mv
        elif command == 'mv':
            return self._cmd_mv(args)
        
        # find
        elif command == 'find':
            return self._cmd_find(args)
        
        # grep
        elif command == 'grep':
            return self._cmd_grep(args)
        
        # chmod
        elif command == 'chmod':
            return self._cmd_chmod(args)
        
        # head
        elif command == 'head':
            return self._cmd_head(args)
        
        # tail
        elif command == 'tail':
            return self._cmd_tail(args)
        
        # wc
        elif command == 'wc':
            return self._cmd_wc(args)
        
        # clear
        elif command == 'clear':
            return self._make_response(True, '__CLEAR__', '')
        
        # help
        elif command == 'help':
            return self._cmd_help(args)
        
        # man
        elif command == 'man':
            return self._cmd_man(args)
        
        else:
            return self._make_response(False, '', f"Command not implemented: {command}")
    
    def _cmd_ls(self, args: List[str]) -> Dict:
        """ls 명령어"""
        show_all = '-a' in args or '--all' in args
        long_format = '-l' in args
        
        # -la 또는 -al 같은 조합 옵션 처리
        combined_opts = [arg for arg in args if arg.startswith('-') and len(arg) > 2]
        for opt in combined_opts:
            if 'a' in opt:
                show_all = True
            if 'l' in opt:
                long_format = True
        
        paths = [arg for arg in args if not arg.startswith('-')]
        path = paths[0] if paths else '.'
        
        success, output = self.fs.ls(path, show_all, long_format)
        return self._make_response(success, output, '' if success else output)
    
    def _cmd_cd(self, args: List[str]) -> Dict:
        """cd 명령어"""
        path = args[0] if args else None
        success, error = self.fs.cd(path)
        return self._make_response(success, '', error)
    
    def _cmd_pwd(self, args: List[str]) -> Dict:
        """pwd 명령어"""
        return self._make_response(True, self.fs.pwd(), '')
    
    def _cmd_mkdir(self, args: List[str]) -> Dict:
        """mkdir 명령어"""
        if not args:
            return self._make_response(False, '', "mkdir: missing operand")
        
        for path in args:
            success, error = self.fs.mkdir(path)
            if not success:
                return self._make_response(False, '', error)
        
        return self._make_response(True, '', '')
    
    def _cmd_rmdir(self, args: List[str]) -> Dict:
        """rmdir 명령어"""
        if not args:
            return self._make_response(False, '', "rmdir: missing operand")
        
        for path in args:
            success, error = self.fs.rm(path, recursive=False, force=False)
            if not success:
                return self._make_response(False, '', error)
        
        return self._make_response(True, '', '')
    
    def _cmd_rm(self, args: List[str]) -> Dict:
        """rm 명령어"""
        if not args:
            return self._make_response(False, '', "rm: missing operand")
        
        recursive = '-r' in args or '-R' in args or '--recursive' in args
        force = '-f' in args or '--force' in args
        
        # -rf 같은 조합 옵션 처리
        combined_opts = [arg for arg in args if arg.startswith('-') and len(arg) > 2]
        for opt in combined_opts:
            if 'r' in opt or 'R' in opt:
                recursive = True
            if 'f' in opt:
                force = True
        
        paths = [arg for arg in args if not arg.startswith('-')]
        
        if not paths:
            return self._make_response(False, '', "rm: missing operand")
        
        for path in paths:
            success, error = self.fs.rm(path, recursive, force)
            if not success and not force:
                return self._make_response(False, '', error)
        
        return self._make_response(True, '', '')
    
    def _cmd_touch(self, args: List[str]) -> Dict:
        """touch 명령어"""
        if not args:
            return self._make_response(False, '', "touch: missing file operand")
        
        for path in args:
            success, error = self.fs.touch(path)
            if not success:
                return self._make_response(False, '', error)
        
        return self._make_response(True, '', '')
    
    def _cmd_cat(self, args: List[str]) -> Dict:
        """cat 명령어"""
        if not args:
            return self._make_response(False, '', "cat: missing file operand")
        
        outputs = []
        for path in args:
            success, output = self.fs.cat(path)
            if not success:
                return self._make_response(False, '', output)
            outputs.append(output)
        
        return self._make_response(True, '\n'.join(outputs), '')
    
    def _cmd_echo(self, args: List[str]) -> Dict:
        """echo 명령어"""
        # 리다이렉션 처리
        if '>' in args:
            idx = args.index('>')
            text = ' '.join(args[:idx])
            file_path = args[idx + 1] if idx + 1 < len(args) else None
            if not file_path:
                return self._make_response(False, '', "echo: missing file operand")
            success, error = self.fs.echo(text, append=False, file_path=file_path)
            return self._make_response(success, '', error)
        
        elif '>>' in args:
            idx = args.index('>>')
            text = ' '.join(args[:idx])
            file_path = args[idx + 1] if idx + 1 < len(args) else None
            if not file_path:
                return self._make_response(False, '', "echo: missing file operand")
            success, error = self.fs.echo(text, append=True, file_path=file_path)
            return self._make_response(success, '', error)
        
        else:
            text = ' '.join(args)
            success, output = self.fs.echo(text)
            return self._make_response(success, output, '')
    
    def _cmd_cp(self, args: List[str]) -> Dict:
        """cp 명령어"""
        if len(args) < 2:
            return self._make_response(False, '', "cp: missing file operand")
        
        source = args[-2]
        dest = args[-1]
        
        success, error = self.fs.cp(source, dest)
        return self._make_response(success, '', error)
    
    def _cmd_mv(self, args: List[str]) -> Dict:
        """mv 명령어"""
        if len(args) < 2:
            return self._make_response(False, '', "mv: missing file operand")
        
        source = args[-2]
        dest = args[-1]
        
        success, error = self.fs.mv(source, dest)
        return self._make_response(success, '', error)
    
    def _cmd_find(self, args: List[str]) -> Dict:
        """find 명령어"""
        path = '.'
        name_pattern = None
        
        # -name 옵션 처리
        if '-name' in args:
            idx = args.index('-name')
            if idx + 1 < len(args):
                name_pattern = args[idx + 1].strip('"\'')
            
            # path 추출
            path_args = [arg for arg in args[:idx] if not arg.startswith('-')]
            if path_args:
                path = path_args[0]
        else:
            path_args = [arg for arg in args if not arg.startswith('-')]
            if path_args:
                path = path_args[0]
        
        success, output = self.fs.find(path, name_pattern)
        return self._make_response(success, output, '' if success else output)
    
    def _cmd_grep(self, args: List[str]) -> Dict:
        """grep 명령어"""
        if len(args) < 2:
            return self._make_response(False, '', "grep: missing pattern or file")
        
        pattern = args[0]
        file_path = args[1]
        
        success, output = self.fs.grep(pattern, file_path)
        return self._make_response(success, output, '' if success else output)
    
    def _cmd_chmod(self, args: List[str]) -> Dict:
        """chmod 명령어"""
        if len(args) < 2:
            return self._make_response(False, '', "chmod: missing operand")
        
        permissions = args[0]
        path = args[1]
        
        success, error = self.fs.chmod(permissions, path)
        return self._make_response(success, '', error)
    
    def _cmd_head(self, args: List[str]) -> Dict:
        """head 명령어"""
        lines = 10
        
        # -n 옵션 처리
        if '-n' in args:
            idx = args.index('-n')
            if idx + 1 < len(args):
                try:
                    lines = int(args[idx + 1])
                except ValueError:
                    return self._make_response(False, '', "head: invalid number of lines")
        
        files = [arg for arg in args if not arg.startswith('-') and arg.isdigit() == False]
        if not files:
            return self._make_response(False, '', "head: missing file operand")
        
        success, content = self.fs.cat(files[0])
        if not success:
            return self._make_response(False, '', content)
        
        output_lines = content.split('\n')[:lines]
        return self._make_response(True, '\n'.join(output_lines), '')
    
    def _cmd_tail(self, args: List[str]) -> Dict:
        """tail 명령어"""
        lines = 10
        
        # -n 옵션 처리
        if '-n' in args:
            idx = args.index('-n')
            if idx + 1 < len(args):
                try:
                    lines = int(args[idx + 1])
                except ValueError:
                    return self._make_response(False, '', "tail: invalid number of lines")
        
        files = [arg for arg in args if not arg.startswith('-') and arg.isdigit() == False]
        if not files:
            return self._make_response(False, '', "tail: missing file operand")
        
        success, content = self.fs.cat(files[0])
        if not success:
            return self._make_response(False, '', content)
        
        output_lines = content.split('\n')[-lines:]
        return self._make_response(True, '\n'.join(output_lines), '')
    
    def _cmd_wc(self, args: List[str]) -> Dict:
        """wc 명령어"""
        if not args:
            return self._make_response(False, '', "wc: missing file operand")
        
        file_path = args[0]
        success, content = self.fs.cat(file_path)
        
        if not success:
            return self._make_response(False, '', content)
        
        lines = len(content.split('\n'))
        words = len(content.split())
        chars = len(content)
        
        output = f"  {lines}  {words}  {chars} {file_path}"
        return self._make_response(True, output, '')
    
    def _cmd_help(self, args: List[str]) -> Dict:
        """help 명령어"""
        help_text = """Available commands:
  ls      - list directory contents
  cd      - change directory
  pwd     - print working directory
  mkdir   - make directories
  rm      - remove files or directories
  touch   - create empty file
  cat     - display file contents
  echo    - display text
  cp      - copy files
  mv      - move/rename files
  find    - search for files
  grep    - search text patterns
  chmod   - change file permissions
  head    - output first part of files
  tail    - output last part of files
  wc      - word, line, character count
  clear   - clear terminal screen
  help    - show this help message
  
Type 'man <command>' for more information."""
        return self._make_response(True, help_text, '')
    
    def _cmd_man(self, args: List[str]) -> Dict:
        """man 명령어"""
        if not args:
            return self._make_response(False, '', "What manual page do you want?")
        
        command = args[0]
        
        man_pages = {
            'ls': 'ls - list directory contents\nUsage: ls [OPTION]... [FILE]...\nOptions: -a (all), -l (long format)',
            'cd': 'cd - change directory\nUsage: cd [DIRECTORY]\nChange the current directory to DIRECTORY.',
            'pwd': 'pwd - print working directory\nUsage: pwd\nPrint the current working directory.',
            'mkdir': 'mkdir - make directories\nUsage: mkdir DIRECTORY...\nCreate the DIRECTORY(ies), if they do not already exist.',
            'rm': 'rm - remove files or directories\nUsage: rm [OPTION]... FILE...\nOptions: -r (recursive), -f (force)',
            'cat': 'cat - concatenate files and print\nUsage: cat [FILE]...\nConcatenate FILE(s) to standard output.',
        }
        
        if command in man_pages:
            return self._make_response(True, man_pages[command], '')
        else:
            return self._make_response(False, '', f"No manual entry for {command}")
    
    def get_history(self) -> List[str]:
        """명령어 히스토리 반환"""
        return self.history.copy()
    
    def reset(self):
        """실행 엔진 초기화"""
        self.history.clear()
        self.command_count = 0
