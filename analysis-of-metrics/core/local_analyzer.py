"""
Local Repository Analyzer - Analisa repositórios localmente
"""
import os
from pathlib import Path
from typing import Dict, List, Set


class LocalRepoAnalyzer:
    """Classe para análise local de repositórios"""
    
    # Extensões de arquivos a ignorar para contagem
    IGNORED_EXTENSIONS = {
        # Arquivos de build e compilados
        '.pyc', '.pyo', '.pyd', '.so', '.dll', '.dylib', '.exe',
        '.class', '.jar', '.war', '.o', '.obj', '.a', '.lib',
        # Cache e temporários
        '.cache', '.tmp', '.temp', '.swp', '.swo', '.DS_Store',
        # Logs
        '.log',
        # Imagens e mídia (opcional - comente se quiser contar)
        # '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico', '.webp',
        # '.mp4', '.mp3', '.avi', '.mov', '.wav', '.flac',
    }
    
    # Diretórios a ignorar
    IGNORED_DIRS = {
        '.git', '__pycache__', 'node_modules', 'venv', 'env',
        '.venv', 'virtualenv', 'build', 'dist', '.idea', '.vscode',
        'coverage', '.pytest_cache', '.mypy_cache', '.tox',
        'target', 'bin', 'obj', '.gradle', '.m2', 'vendor',
        'packages', 'bower_components', '.bundle', 'tmp', 'temp',
        'logs', '.sass-cache', '.next', 'out', '.nuxt', '.output',
    }
    
    def __init__(self):
        pass
    
    def count_feature_files(self, repo_path: str) -> Dict:
        """
        Conta arquivos .feature no repositório
        
        Args:
            repo_path: Caminho do repositório
        
        Returns:
            Dicionário com informações sobre arquivos .feature
        """
        path = Path(repo_path)
        
        if not path.exists():
            return {
                'feature_count': 0,
                'feature_files': [],
                'path_exists': False
            }
        
        feature_files = []
        
        try:
            for feature_file in path.rglob('*.feature'):
                # Ignora arquivos em diretórios a serem ignorados
                if any(ignored in feature_file.parts for ignored in self.IGNORED_DIRS):
                    continue
                
                try:
                    relative_path = feature_file.relative_to(path)
                    file_size = feature_file.stat().st_size
                    
                    feature_files.append({
                        'path': str(relative_path),
                        'full_path': str(feature_file),
                        'size': file_size,
                        'directory': str(relative_path.parent)
                    })
                except Exception as e:
                    print(f"  ⚠️  Erro ao processar {feature_file}: {e}")
                    continue
        
        except Exception as e:
            print(f"  ⚠️  Erro ao buscar arquivos .feature: {e}")
            return {
                'feature_count': 0,
                'feature_files': [],
                'path_exists': True,
                'error': str(e)
            }
        
        return {
            'feature_count': len(feature_files),
            'feature_files': feature_files,
            'path_exists': True
        }
    
    def count_all_files(self, repo_path: str, include_ignored: bool = False) -> Dict:
        """
        Conta todos os arquivos no repositório
        
        Args:
            repo_path: Caminho do repositório
            include_ignored: Se True, conta também arquivos normalmente ignorados
        
        Returns:
            Dicionário com informações sobre arquivos
        """
        path = Path(repo_path)
        
        if not path.exists():
            return {
                'total_files': 0,
                'total_directories': 0,
                'path_exists': False
            }
        
        file_count = 0
        dir_count = 0
        files_by_extension = {}
        largest_files = []
        
        try:
            for item in path.rglob('*'):
                # Ignora diretórios na lista de ignorados
                if not include_ignored:
                    if any(ignored in item.parts for ignored in self.IGNORED_DIRS):
                        continue
                
                try:
                    if item.is_file():
                        file_count += 1
                        
                        # Contagem por extensão
                        ext = item.suffix.lower()
                        if ext:
                            files_by_extension[ext] = files_by_extension.get(ext, 0) + 1
                        
                        # Ignora extensões da lista
                        if not include_ignored and ext in self.IGNORED_EXTENSIONS:
                            continue
                        
                        # Armazena informações dos maiores arquivos
                        file_size = item.stat().st_size
                        if len(largest_files) < 10:
                            largest_files.append({
                                'path': str(item.relative_to(path)),
                                'size': file_size
                            })
                        else:
                            # Substitui o menor se o atual for maior
                            min_file = min(largest_files, key=lambda x: x['size'])
                            if file_size > min_file['size']:
                                largest_files.remove(min_file)
                                largest_files.append({
                                    'path': str(item.relative_to(path)),
                                    'size': file_size
                                })
                    
                    elif item.is_dir():
                        dir_count += 1
                
                except (PermissionError, OSError):
                    # Ignora arquivos sem permissão de acesso
                    continue
        
        except Exception as e:
            print(f"  ⚠️  Erro ao contar arquivos: {e}")
            return {
                'total_files': 0,
                'total_directories': 0,
                'path_exists': True,
                'error': str(e)
            }
        
        # Ordena maiores arquivos
        largest_files.sort(key=lambda x: x['size'], reverse=True)
        
        # Top 10 extensões mais comuns
        top_extensions = sorted(
            files_by_extension.items(),
            key=lambda x: x[1],
            reverse=True
        )[:10]
        
        return {
            'total_files': file_count,
            'total_directories': dir_count,
            'files_by_extension': dict(top_extensions),
            'total_unique_extensions': len(files_by_extension),
            'largest_files': largest_files[:10],
            'path_exists': True
        }
    
    def get_repository_size(self, repo_path: str) -> Dict:
        """
        Calcula o tamanho total do repositório
        
        Args:
            repo_path: Caminho do repositório
        
        Returns:
            Dicionário com informações de tamanho
        """
        path = Path(repo_path)
        
        if not path.exists():
            return {
                'total_size_bytes': 0,
                'path_exists': False
            }
        
        total_size = 0
        
        try:
            for item in path.rglob('*'):
                if item.is_file():
                    try:
                        total_size += item.stat().st_size
                    except (PermissionError, OSError):
                        continue
        
        except Exception as e:
            print(f"  ⚠️  Erro ao calcular tamanho: {e}")
            return {
                'total_size_bytes': 0,
                'path_exists': True,
                'error': str(e)
            }
        
        return {
            'total_size_bytes': total_size,
            'total_size_mb': round(total_size / (1024 * 1024), 2),
            'total_size_gb': round(total_size / (1024 * 1024 * 1024), 2),
            'path_exists': True
        }
