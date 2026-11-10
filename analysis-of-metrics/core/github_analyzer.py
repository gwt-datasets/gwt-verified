"""
GitHub Analyzer - Analisa repositórios via GitHub API
Versão com tratamento robusto de erros
"""
import time
import logging
from typing import Dict, Optional
from datetime import datetime

try:
    from github import Github, GithubException, RateLimitExceededException
    PYGITHUB_AVAILABLE = True
except ImportError:
    print("⚠️  PyGithub não instalado. Execute: pip install PyGithub")
    PYGITHUB_AVAILABLE = False


class GitHubAnalyzer:
    """Classe para análise de repositórios via GitHub API"""
    
    def __init__(self, token: str, logger: Optional[logging.Logger] = None):
        if not PYGITHUB_AVAILABLE:
            raise ImportError("PyGithub não está instalado")
        
        self.github = Github(token)
        self.logger = logger or self._setup_default_logger()
        self.rate_limit_checked = False
        self._verify_authentication()
    
    def _setup_default_logger(self) -> logging.Logger:
        """Configura logger padrão se nenhum for fornecido"""
        logger = logging.getLogger('GitHubAnalyzer')
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter('%(levelname)s - %(message)s')
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
        return logger
    
    def _verify_authentication(self) -> None:
        """Verifica se a autenticação está funcionando"""
        try:
            user = self.github.get_user()
            self.logger.info(f"✅ Autenticado como: {user.login}")
        except Exception as e:
            self.logger.warning(f"Não foi possível verificar autenticação: {e}")
            self.logger.info("Continuando com token fornecido...")
    
    def check_rate_limit(self) -> Dict:
        """Verifica o rate limit da API"""
        try:
            limits = self.github.get_rate_limit()
            
            return {
                'remaining': limits.resources.core.remaining,
                'limit': limits.resources.core.limit,
                'reset_time': limits.resources.core.reset.strftime('%Y-%m-%d %H:%M:%S') if limits.resources.core.reset else 'unknown'
            }
        except Exception as e:
            self.logger.warning(f"Erro ao verificar rate limit: {e}")
            return {
                'remaining': 0,
                'limit': 5000,
                'reset_time': 'unknown',
                'error': str(e)
            }
    
    def wait_for_rate_limit(self) -> None:
        """Aguarda se o rate limit foi excedido"""
        try:
            limits = self.github.get_rate_limit()
            
            # Verifica o rate limit para operações core (não search)
            if limits.resources.core.remaining < 10:
                reset_timestamp = limits.resources.core.reset.timestamp()
                sleep_time = reset_timestamp - datetime.now().timestamp()
                
                if sleep_time > 0:
                    self.logger.warning(f"Rate limit baixo ({limits.resources.core.remaining} requisições). Aguardando {sleep_time:.2f} segundos...")
                    time.sleep(sleep_time + 1)
            
            # Verifica o rate limit para busca (search)
            if limits.resources.search.remaining == 0:
                reset_timestamp = limits.resources.search.reset.timestamp()
                sleep_time = reset_timestamp - datetime.now().timestamp()
                
                if sleep_time > 0:
                    self.logger.warning(f"Rate limit de busca excedido. Aguardando {sleep_time:.2f} segundos...")
                    time.sleep(sleep_time + 1)
        except Exception as e:
            self.logger.exception(f"Erro ao verificar rate limit: {e}")
            # Se não conseguir checar limites, aguardar um tempo conservador
            time.sleep(10)
    
    def analyze_repository(self, repo_name: str) -> Dict:
        """
        Analisa um repositório e retorna suas estatísticas
        
        Args:
            repo_name: Nome do repositório no formato 'owner/repo'
        
        Returns:
            Dicionário com estatísticas do repositório
        """
        try:
            self.wait_for_rate_limit()
            
            repo = self.github.get_repo(repo_name)
            
            # Informações básicas
            info = {
                'repository': repo_name,
                'stars': repo.stargazers_count,
                'forks': repo.forks_count,
                'watchers': repo.watchers_count,
                'open_issues': repo.open_issues_count,
                'created_at': repo.created_at.isoformat() if repo.created_at else None,
                'updated_at': repo.updated_at.isoformat() if repo.updated_at else None,
                'pushed_at': repo.pushed_at.isoformat() if repo.pushed_at else None,
                'language': repo.language,
                'size_kb': repo.size,
                'default_branch': repo.default_branch,
                'archived': repo.archived,
                'license': repo.license.name if repo.license else None,
            }
            
            # Commits
            try:
                commits = repo.get_commits()
                info['total_commits'] = commits.totalCount
                
                # Último commit
                if commits.totalCount > 0:
                    last_commit = commits[0]
                    info['last_commit_date'] = last_commit.commit.author.date.isoformat()
                    info['last_commit_message'] = last_commit.commit.message[:100]
            except Exception as e:
                self.logger.warning(f"Erro ao obter commits: {e}")
                info['total_commits'] = 0
            
            # Contribuidores
            try:
                contributors = repo.get_contributors()
                info['total_contributors'] = contributors.totalCount
                
                # Top 5 contribuidores - corrigido para usar iteração segura
                top_contributors = []
                for i, contributor in enumerate(contributors):
                    if i >= 5:  # Limita a 5 contribuidores
                        break
                    try:
                        top_contributors.append({
                            'login': contributor.login,
                            'contributions': contributor.contributions
                        })
                    except Exception as e:
                        self.logger.warning(f"Erro ao processar contribuidor: {e}")
                        continue
                
                info['top_contributors'] = top_contributors
            except Exception as e:
                self.logger.warning(f"Erro ao obter contribuidores: {e}")
                info['total_contributors'] = 0
                info['top_contributors'] = []
            
            # Branches
            try:
                branches = repo.get_branches()
                info['total_branches'] = branches.totalCount
            except Exception as e:
                self.logger.warning(f"Erro ao obter branches: {e}")
                info['total_branches'] = 0
            
            # Releases
            try:
                releases = repo.get_releases()
                info['total_releases'] = releases.totalCount
                if releases.totalCount > 0:
                    latest_release = releases[0]
                    info['latest_release'] = {
                        'tag': latest_release.tag_name,
                        'name': latest_release.title,
                        'published_at': latest_release.published_at.isoformat() if latest_release.published_at else None
                    }
            except Exception as e:
                self.logger.warning(f"Erro ao obter releases: {e}")
                info['total_releases'] = 0
            
            # Topics/Tags
            try:
                info['topics'] = repo.get_topics()
            except Exception as e:
                info['topics'] = []
            
            info['api_success'] = True
            info['api_error'] = None
            
            return info
            
        except RateLimitExceededException:
            self.logger.error(f"Rate limit excedido para {repo_name}")
            return {
                'repository': repo_name,
                'api_success': False,
                'api_error': 'rate_limit_exceeded'
            }
        
        except GithubException as e:
            if e.status == 404:
                self.logger.warning(f"Repositório não encontrado: {repo_name}")
                return {
                    'repository': repo_name,
                    'api_success': False,
                    'api_error': 'not_found'
                }
            else:
                self.logger.error(f"Erro ao acessar {repo_name}: {e}")
                return {
                    'repository': repo_name,
                    'api_success': False,
                    'api_error': f'github_error_{e.status}'
                }
        
        except Exception as e:
            self.logger.exception(f"Erro inesperado para {repo_name}: {e}")
            return {
                'repository': repo_name,
                'api_success': False,
                'api_error': 'unexpected_error',
                'error_details': str(e)
            }