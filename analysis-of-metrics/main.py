"""
Main Analysis Script - Orquestra todas as análises
"""
import os
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List
from dotenv import load_dotenv
from tqdm import tqdm

from core.dataset_loader import DatasetLoader
from core.github_analyzer import GitHubAnalyzer
from core.cicd_detector import CICDDetector
from core.local_analyzer import LocalRepoAnalyzer


class RepositoryAnalysisPipeline:
    """Pipeline completo de análise de repositórios"""
    
    # Mapeamento de linguagens para suas extensões principais
    LANGUAGE_EXTENSIONS = {
        'ruby': ['.rb'],
        'nodejs': ['.js', '.ts'],
        'java': ['.java'],
        'python': ['.py'],
        'csharp': ['.cs'],
        'php': ['.php'],
        'go': ['.go'],
        'rust': ['.rs'],
        'kotlin': ['.kt'],
        'scala': ['.scala'],
        'swift': ['.swift'],
        'cpp': ['.cpp', '.cc', '.cxx', '.h', '.hpp'],
        'c': ['.c', '.h'],
    }
    
    def __init__(
        self,
        gwt_path: str,
        projects_path: str,
        github_token: str,
        repos_base_path: str = None
    ):
        print("🚀 Inicializando pipeline de análise...")
        
        self.loader = DatasetLoader(gwt_path, projects_path)
        self.github_analyzer = GitHubAnalyzer(github_token)
        self.cicd_detector = CICDDetector(repos_base_path)
        self.local_analyzer = LocalRepoAnalyzer()
        self.repos_base_path = repos_base_path
        
        self.results = []
        self.start_time = None
        self.end_time = None
    
    def _filter_extensions_by_language(self, language: str, files_by_extension: Dict) -> int:
        """
        Filtra extensões de arquivos baseado na linguagem e retorna a contagem total
        
        Args:
            language: Linguagem do repositório
            files_by_extension: Dicionário com contagem de arquivos por extensão
        
        Returns:
            Total de arquivos das extensões principais da linguagem
        """
        language_lower = language.lower() if language else ''
        
        # Buscar extensões relevantes para a linguagem
        relevant_extensions = self.LANGUAGE_EXTENSIONS.get(language_lower, [])
        
        if not relevant_extensions:
            # Se não encontrar mapeamento específico, tentar inferir
            # Exemplo: se language="Ruby", pegar .rb
            if language_lower:
                # Tentar a extensão mais óbvia
                inferred_ext = f".{language_lower[:2]}"
                relevant_extensions = [inferred_ext]
        
        # Somar apenas as extensões relevantes
        total = 0
        for ext in relevant_extensions:
            total += files_by_extension.get(ext, 0)
        
        return total
    
    def run_analysis(self, limit: int = None, skip_github: bool = False) -> List[Dict]:
        """
        Executa análise completa dos repositórios
        
        Args:
            limit: Limite de repositórios a analisar (None = todos)
            skip_github: Se True, pula análise via GitHub API
        
        Returns:
            Lista com resultados da análise
        """
        self.start_time = datetime.now()
        print(f"\n⏰ Início: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        # Carregar datasets
        self.loader.load_datasets()
        
        # Estatísticas gerais
        stats = self.loader.get_statistics()
        print(f"\n📊 Estatísticas Gerais:")
        print(f"  • Total de entradas no GWT: {stats['total_entries']}")
        print(f"  • Repositórios únicos: {stats['unique_repositories']}")
        print(f"  • Total de arquivos .feature: {stats['total_feature_files']}")
        print(f"  • Distribuição por linguagem: {stats['language_distribution']}")
        
        # Obter repositórios únicos
        unique_repos = self.loader.get_unique_repositories()
        
        if limit:
            unique_repos = unique_repos[:limit]
            print(f"\n⚠️  Limitando análise a {limit} repositórios")
        
        # Verificar rate limit inicial
        if not skip_github:
            rate_limit = self.github_analyzer.check_rate_limit()
            print(f"\n🔍 GitHub API Rate Limit:")
            print(f"  • Disponível: {rate_limit['remaining']}/{rate_limit['limit']}")
            print(f"  • Reset em: {rate_limit['reset_time']}")
        
        # Análise de cada repositório
        print(f"\n🔬 Analisando {len(unique_repos)} repositórios...\n")
        
        for repo_info in tqdm(unique_repos, desc="Progresso"):
            repo_name = repo_info['repository']
            repo_path = repo_info['normalized_repo_path']
            language = repo_info['language']
            
            print(f"\n📦 {repo_name}")
            
            result = {
                'repository': repo_name,
                'language': language,
                'local_path': repo_path,
                'feature_files_from_dataset': repo_info['feature_count'],
                'analysis_timestamp': datetime.now().isoformat(),
            }
            
            # 1. Análise via GitHub API
            if not skip_github:
                print(f"  🔍 Consultando GitHub API...")
                github_info = self.github_analyzer.analyze_repository(repo_name)
                
                # Filtrar campos desnecessários
                filtered_github = {
                    'repository': github_info.get('repository'),
                    'stars': github_info.get('stars'),
                    'forks': github_info.get('forks'),
                    'watchers': github_info.get('watchers'),
                    'open_issues': github_info.get('open_issues'),
                    'created_at': github_info.get('created_at'),
                    'updated_at': github_info.get('updated_at'),
                    'pushed_at': github_info.get('pushed_at'),
                    'language': github_info.get('language'),
                    'size_kb': github_info.get('size_kb'),
                    'default_branch': github_info.get('default_branch'),
                    'archived': github_info.get('archived'),
                    'total_commits': github_info.get('total_commits'),
                    'last_commit_date': github_info.get('last_commit_date'),
                    'total_contributors': github_info.get('total_contributors'),
                    'total_branches': github_info.get('total_branches'),
                    'total_releases': github_info.get('total_releases'),
                    'latest_release': github_info.get('latest_release'),
                    'api_success': github_info.get('api_success'),
                    'api_error': github_info.get('api_error'),
                }
                
                result['github'] = filtered_github
                time.sleep(1)  # Pausa para evitar rate limit
            else:
                result['github'] = {'skipped': True}
            
            # 2. Análise local - CI/CD
            print(f"  🔧 Detectando CI/CD...")
            cicd_info = self.cicd_detector.detect_cicd(repo_path)
            result['cicd'] = cicd_info
            
            if cicd_info.get('has_cicd') and 'github_actions' in cicd_info.get('cicd_tools', []):
                workflows = self.cicd_detector.get_github_workflows(repo_path)
                result['cicd']['github_workflows'] = workflows
            
            # 3. Análise local - Arquivos .feature
            print(f"  📄 Contando arquivos .feature localmente...")
            feature_info = self.local_analyzer.count_feature_files(repo_path)
            
            # Armazenar apenas a contagem total de .feature
            result['total_feature_files'] = feature_info.get('feature_count', 0)
            
            # 4. Análise local - Contagem de todos os arquivos
            print(f"  📁 Contando arquivos do projeto...")
            files_info = self.local_analyzer.count_all_files(repo_path)
            
            # Total geral de arquivos
            result['total_files'] = files_info.get('total_files', 0)
            
            # Filtrar apenas extensões da linguagem principal
            files_by_extension = files_info.get('files_by_extension', {})
            language_files_count = self._filter_extensions_by_language(language, files_by_extension)
            result['total_language_files'] = language_files_count
            
            # 5. Tamanho do repositório (apenas bytes)
            size_info = self.local_analyzer.get_repository_size(repo_path)
            result['repository_size_bytes'] = size_info.get('total_size_bytes', 0)
            
            # Adicionar aos resultados
            self.results.append(result)
            
            print(f"  ✅ Análise concluída")
        
        self.end_time = datetime.now()
        duration = (self.end_time - self.start_time).total_seconds()
        
        print(f"\n✨ Análise finalizada!")
        print(f"⏰ Duração: {duration:.2f} segundos ({duration/60:.2f} minutos)")
        
        return self.results
    
    def save_results(self, output_path: str = "analysis-of-metrics.json") -> None:
        """Salva resultados em arquivo JSON"""
        output = {
            'metadata': {
                'analysis_start': self.start_time.isoformat() if self.start_time else None,
                'analysis_end': self.end_time.isoformat() if self.end_time else None,
                'duration_seconds': (self.end_time - self.start_time).total_seconds() if self.start_time and self.end_time else None,
                'total_repositories_analyzed': len(self.results),
            },
            'results': self.results
        }
        
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        
        print(f"\n💾 Resultados salvos em: {output_file.absolute()}")
    
    def generate_summary(self) -> Dict:
        """Gera sumário estatístico dos resultados"""
        if not self.results:
            return {}
        
        summary = {
            'total_analyzed': len(self.results),
            'github_api': {
                'successful': sum(1 for r in self.results if r.get('github', {}).get('api_success')),
                'failed': sum(1 for r in self.results if not r.get('github', {}).get('api_success')),
            },
            'cicd': {
                'with_cicd': sum(1 for r in self.results if r.get('cicd', {}).get('has_cicd')),
                'without_cicd': sum(1 for r in self.results if not r.get('cicd', {}).get('has_cicd')),
                'tools_distribution': {}
            },
            'features': {
                'total_from_dataset': sum(r.get('feature_files_from_dataset', 0) for r in self.results),
                'total_found_locally': sum(r.get('total_feature_files', 0) for r in self.results),
            },
            'files': {
                'total_files': sum(r.get('total_files', 0) for r in self.results),
                'total_language_files': sum(r.get('total_language_files', 0) for r in self.results),
            },
            'size': {
                'total_size_bytes': sum(r.get('repository_size_bytes', 0) for r in self.results),
            }
        }
        
        # Distribuição de ferramentas CI/CD
        for result in self.results:
            tools = result.get('cicd', {}).get('cicd_tools', [])
            for tool in tools:
                summary['cicd']['tools_distribution'][tool] = summary['cicd']['tools_distribution'].get(tool, 0) + 1
        
        return summary
    
    def print_summary(self) -> None:
        """Imprime sumário dos resultados"""
        summary = self.generate_summary()
        
        print(f"\n" + "="*60)
        print(f"📊 SUMÁRIO DA ANÁLISE")
        print("="*60)
        
        print(f"\n🔢 TOTAL:")
        print(f"  • Repositórios analisados: {summary['total_analyzed']}")
        
        print(f"\n🔍 GITHUB API:")
        print(f"  • Sucesso: {summary['github_api']['successful']}")
        print(f"  • Falhas: {summary['github_api']['failed']}")
        
        print(f"\n🔧 CI/CD:")
        print(f"  • Com CI/CD: {summary['cicd']['with_cicd']}")
        print(f"  • Sem CI/CD: {summary['cicd']['without_cicd']}")
        print(f"  • Ferramentas detectadas:")
        for tool, count in sorted(summary['cicd']['tools_distribution'].items(), key=lambda x: x[1], reverse=True):
            print(f"    - {tool}: {count}")
        
        print(f"\n📄 ARQUIVOS .FEATURE:")
        print(f"  • Total no dataset: {summary['features']['total_from_dataset']}")
        print(f"  • Total encontrado localmente: {summary['features']['total_found_locally']}")
        
        print(f"\n📁 ARQUIVOS:")
        print(f"  • Total de arquivos: {summary['files']['total_files']:,}")
        print(f"  • Total de arquivos da linguagem principal: {summary['files']['total_language_files']:,}")
        
        print(f"\n💾 TAMANHO:")
        total_gb = summary['size']['total_size_bytes'] / (1024 ** 3)
        print(f"  • Tamanho total: {total_gb:.2f} GB ({summary['size']['total_size_bytes']:,} bytes)")
        
        print("="*60)


def main():
    """Função principal"""
    # Carregar variáveis de ambiente
    load_dotenv()
    
    # Configurações
    GITHUB_TOKEN = os.getenv('GITHUB_TOKEN')
    REPOS_BASE_PATH = os.getenv('REPOS_BASE_PATH')
    
    print(GITHUB_TOKEN)
    
    # Caminhos dos datasets (ajuste conforme necessário)
    GWT_PATH = "./data/GivenWhenThen.json"
    PROJECTS_PATH = "./data/projects-dataset.json"
    
    # Validações
    if not GITHUB_TOKEN:
        print("❌ GITHUB_TOKEN não configurado!")
        print("   Configure no arquivo .env ou exporte a variável de ambiente")
        return
    
    if not os.path.exists(GWT_PATH):
        print(f"❌ Arquivo não encontrado: {GWT_PATH}")
        return
    
    if not os.path.exists(PROJECTS_PATH):
        print(f"❌ Arquivo não encontrado: {PROJECTS_PATH}")
        return
    
    # Criar pipeline
    pipeline = RepositoryAnalysisPipeline(
        gwt_path=GWT_PATH,
        projects_path=PROJECTS_PATH,
        github_token=GITHUB_TOKEN,
        repos_base_path=REPOS_BASE_PATH
    )
    
    # Executar análise
    # Use limit=10 para testar com poucos repositórios
    # Use skip_github=True para pular a API do GitHub (útil para testes)
    pipeline.run_analysis(
        limit=None,  # None = todos os repositórios
        skip_github=False
    )
    
    # Salvar resultados
    pipeline.save_results("output/analysis-of-metrics.json")
    
    # Imprimir sumário
    pipeline.print_summary()


if __name__ == "__main__":
    main()