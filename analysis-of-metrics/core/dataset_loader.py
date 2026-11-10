"""
Dataset Loader - Carrega e processa os datasets JSON
"""
import json
from typing import Dict, List, Set
from pathlib import Path


class DatasetLoader:
    """Classe para carregar e processar os datasets"""
    
    def __init__(self, given_when_then_path: str, projects_dataset_path: str):
        self.gwt_path = Path(given_when_then_path)
        self.projects_path = Path(projects_dataset_path)
        self.gwt_data = []
        self.projects_data = {}
        
    def load_datasets(self) -> None:
        """Carrega ambos os datasets"""
        print("📂 Carregando datasets...")
        
        # Carregar GivenWhenThen.json
        with open(self.gwt_path, 'r', encoding='utf-8') as f:
            self.gwt_data = json.load(f)
        print(f"  ✓ GivenWhenThen.json: {len(self.gwt_data)} entradas")
        
        # Carregar projects-dataset.json
        with open(self.projects_path, 'r', encoding='utf-8') as f:
            self.projects_data = json.load(f)
        total_repos = self.projects_data.get('metadata', {}).get('total_unique_repositories', 0)
        print(f"  ✓ projects-dataset.json: {total_repos} repositórios únicos")
    
    def get_unique_repositories(self) -> List[Dict]:
        """
        Retorna lista de repositórios únicos com suas informações agregadas
        """
        repo_map = {}
        
        for entry in self.gwt_data:
            repo_name = entry['repository']
            language = entry['language']
            normalized_path = entry['normalized_repo_path']
            feature_file = entry['feature_file']
            
            if repo_name not in repo_map:
                repo_map[repo_name] = {
                    'repository': repo_name,
                    'language': language,
                    'normalized_repo_path': normalized_path,
                    'feature_files': [],
                    'feature_count': 0
                }
            
            repo_map[repo_name]['feature_files'].append(feature_file)
            repo_map[repo_name]['feature_count'] += 1
        
        return list(repo_map.values())
    
    def get_repository_discovery_info(self, repo_name: str) -> Dict:
        """
        Busca informações do repositório no projects-dataset.json
        """
        repositories = self.projects_data.get('repositories', {})
        
        for language, repos in repositories.items():
            for repo in repos:
                if repo['name'] == repo_name:
                    return repo
        
        return {}
    
    def get_total_feature_files(self) -> int:
        """Retorna o total de arquivos .feature no dataset"""
        return len(self.gwt_data)
    
    def get_statistics(self) -> Dict:
        """Retorna estatísticas gerais dos datasets"""
        unique_repos = self.get_unique_repositories()
        
        language_dist = {}
        for repo in unique_repos:
            lang = repo['language']
            language_dist[lang] = language_dist.get(lang, 0) + 1
        
        return {
            'total_entries': len(self.gwt_data),
            'unique_repositories': len(unique_repos),
            'total_feature_files': self.get_total_feature_files(),
            'language_distribution': language_dist
        }
