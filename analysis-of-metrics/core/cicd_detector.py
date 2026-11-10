"""
CI/CD Detector - Detecta configurações de CI/CD nos repositórios
"""
import os
from pathlib import Path
from typing import Dict, List


class CICDDetector:
    """Classe para detectar configurações de CI/CD em repositórios"""
    
    # Arquivos e diretórios conhecidos de CI/CD
    CICD_INDICATORS = {
        'github_actions': [
            '.github/workflows',
        ],
        'travis_ci': [
            '.travis.yml',
        ],
        'circle_ci': [
            '.circleci/config.yml',
            '.circleci',
        ],
        'jenkins': [
            'Jenkinsfile',
            'jenkins.yml',
        ],
        'gitlab_ci': [
            '.gitlab-ci.yml',
        ],
        'azure_pipelines': [
            'azure-pipelines.yml',
            '.azure-pipelines.yml',
        ],
        'bitbucket_pipelines': [
            'bitbucket-pipelines.yml',
        ],
        'appveyor': [
            'appveyor.yml',
            '.appveyor.yml',
        ],
        'drone': [
            '.drone.yml',
        ],
        'buddy': [
            'buddy.yml',
        ],
        'semaphore': [
            '.semaphore/semaphore.yml',
        ],
        'wercker': [
            'wercker.yml',
        ],
        'codeship': [
            'codeship-services.yml',
            'codeship-steps.yml',
        ],
    }
    
    def __init__(self, base_path: str = None):
        self.base_path = Path(base_path) if base_path else None
    
    def detect_cicd(self, repo_path: str) -> Dict:
        """
        Detecta configurações de CI/CD em um repositório
        
        Args:
            repo_path: Caminho do repositório
        
        Returns:
            Dicionário com informações de CI/CD detectadas
        """
        path = Path(repo_path)
        
        if not path.exists():
            return {
                'has_cicd': False,
                'cicd_tools': [],
                'path_exists': False,
                'error': 'path_not_found'
            }
        
        detected_tools = []
        cicd_files = []
        
        for tool_name, indicators in self.CICD_INDICATORS.items():
            for indicator in indicators:
                indicator_path = path / indicator
                
                if indicator_path.exists():
                    detected_tools.append(tool_name)
                    
                    # Se for arquivo, adiciona
                    if indicator_path.is_file():
                        cicd_files.append({
                            'tool': tool_name,
                            'path': str(indicator_path.relative_to(path)),
                            'type': 'file'
                        })
                    # Se for diretório, lista arquivos dentro (até 1 nível)
                    elif indicator_path.is_dir():
                        workflow_files = []
                        try:
                            for item in indicator_path.iterdir():
                                if item.is_file():
                                    workflow_files.append(item.name)
                        except PermissionError:
                            pass
                        
                        cicd_files.append({
                            'tool': tool_name,
                            'path': str(indicator_path.relative_to(path)),
                            'type': 'directory',
                            'files': workflow_files
                        })
                    
                    break  # Encontrou o indicador, não precisa verificar outros do mesmo tool
        
        # Remove duplicatas
        detected_tools = list(set(detected_tools))
        
        return {
            'has_cicd': len(detected_tools) > 0,
            'cicd_tools': detected_tools,
            'cicd_count': len(detected_tools),
            'cicd_files': cicd_files,
            'path_exists': True
        }
    
    def get_github_workflows(self, repo_path: str) -> List[Dict]:
        """
        Obtém lista detalhada de workflows do GitHub Actions
        
        Args:
            repo_path: Caminho do repositório
        
        Returns:
            Lista de workflows encontrados
        """
        path = Path(repo_path) / '.github' / 'workflows'
        
        if not path.exists():
            return []
        
        workflows = []
        
        try:
            for workflow_file in path.glob('*.yml'):
                workflows.append({
                    'name': workflow_file.name,
                    'path': str(workflow_file.relative_to(repo_path)),
                    'size': workflow_file.stat().st_size
                })
            
            for workflow_file in path.glob('*.yaml'):
                workflows.append({
                    'name': workflow_file.name,
                    'path': str(workflow_file.relative_to(repo_path)),
                    'size': workflow_file.stat().st_size
                })
        except PermissionError:
            pass
        
        return workflows
