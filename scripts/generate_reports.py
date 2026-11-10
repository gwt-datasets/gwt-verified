"""
Report Generator - Gera relatórios em diferentes formatos
"""
import json
import pandas as pd
from pathlib import Path
from typing import Dict, List
from datetime import datetime

# Verificar disponibilidade de openpyxl
try:
    import openpyxl
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


class ReportGenerator:
    """Classe para gerar relatórios a partir dos resultados da análise"""
    
    def __init__(self, results_file: str, gwt_file: str = None):
        with open(results_file, 'r', encoding='utf-8') as f:
            self.data = json.load(f)
        
        self.metadata = self.data.get('metadata', {})
        self.results = self.data.get('results', [])
        
        # Carregar GivenWhenThen.json se fornecido
        self.gwt_data = []
        if gwt_file and Path(gwt_file).exists():
            with open(gwt_file, 'r', encoding='utf-8') as f:
                self.gwt_data = json.load(f)
    
    def generate_csv_summary(self, output_file: str = "summary_report.csv") -> None:
        """Gera CSV com sumário completo dos repositórios (todas as métricas)"""
        rows = []
        
        for result in self.results:
            github = result.get('github', {})
            cicd = result.get('cicd', {})
            
            row = {
                # Identificação
                'repository': result.get('repository'),
                'language': result.get('language'),
                
                # Métricas GitHub
                'stars': github.get('stars'),
                'forks': github.get('forks'),
                'watchers': github.get('watchers'),
                'open_issues': github.get('open_issues'),
                'total_commits': github.get('total_commits'),
                'total_contributors': github.get('total_contributors'),
                'total_branches': github.get('total_branches'),
                'total_releases': github.get('total_releases'),
                
                # CI/CD
                'has_cicd': cicd.get('has_cicd'),
                'cicd_tools_count': cicd.get('cicd_count', 0),
                'cicd_tools': ', '.join(cicd.get('cicd_tools', [])),
                
                # Features
                'feature_files_dataset': result.get('feature_files_from_dataset'),
                'total_feature_files': result.get('total_feature_files'),
                'feature_files_match': result.get('feature_files_from_dataset') == result.get('total_feature_files'),
                
                # Arquivos
                'total_files': result.get('total_files'),
                'total_language_files': result.get('total_language_files'),
                
                # Tamanho
                'repository_size_bytes': result.get('repository_size_bytes'),
                'repository_size_mb': round(result.get('repository_size_bytes', 0) / (1024 * 1024), 2),
                'repository_size_gb': round(result.get('repository_size_bytes', 0) / (1024 ** 3), 4),
                
                # Datas
                'created_at': github.get('created_at'),
                'updated_at': github.get('updated_at'),
                'pushed_at': github.get('pushed_at'),
                'last_commit_date': github.get('last_commit_date'),
                
                # Status
                'archived': github.get('archived'),
                'api_success': github.get('api_success'),
            }
            
            rows.append(row)
        
        df = pd.DataFrame(rows)
        df.to_csv(output_file, index=False, encoding='utf-8')
        print(f"✅ Relatório CSV salvo: {output_file}")
    
    def generate_excel_metrics(self, output_file: str = "metrics_report.xlsx") -> None:
        """
        Gera planilha Excel com múltiplas abas e métricas ordenáveis
        """
        if not OPENPYXL_AVAILABLE:
            print(f"⚠️  openpyxl não está instalado. Pulando geração de Excel.")
            print(f"   Para instalar: pip install openpyxl")
            return
        
        print(f"📊 Gerando planilha Excel de métricas...")
        
        # Preparar dados principais
        rows = []
        for result in self.results:
            github = result.get('github', {})
            cicd = result.get('cicd', {})
            
            row = {
                # Identificação
                'repository': result.get('repository'),
                'language': result.get('language'),
                
                # Métricas GitHub
                'stars': github.get('stars', 0),
                'forks': github.get('forks', 0),
                'watchers': github.get('watchers', 0),
                'open_issues': github.get('open_issues', 0),
                'total_commits': github.get('total_commits', 0),
                'total_contributors': github.get('total_contributors', 0),
                'total_branches': github.get('total_branches', 0),
                'total_releases': github.get('total_releases', 0),
                
                # CI/CD
                'has_cicd': cicd.get('has_cicd', False),
                'cicd_tools_count': cicd.get('cicd_count', 0),
                'cicd_tools': ', '.join(cicd.get('cicd_tools', [])),
                
                # Arquivos
                'feature_files_dataset': result.get('feature_files_from_dataset', 0),
                'total_feature_files': result.get('total_feature_files', 0),
                'feature_files_match': result.get('feature_files_from_dataset', 0) == result.get('total_feature_files', 0),
                'total_files': result.get('total_files', 0),
                'total_language_files': result.get('total_language_files', 0),
                
                # Tamanho
                'repository_size_bytes': result.get('repository_size_bytes', 0),
                'repository_size_mb': round(result.get('repository_size_bytes', 0) / (1024 * 1024), 2),
                'repository_size_gb': round(result.get('repository_size_bytes', 0) / (1024 ** 3), 4),
                
                # Datas
                'created_at': github.get('created_at'),
                'updated_at': github.get('updated_at'),
                'pushed_at': github.get('pushed_at'),
                'last_commit_date': github.get('last_commit_date'),
                
                # Status
                'archived': github.get('archived', False),
                'api_success': github.get('api_success', False),
            }
            rows.append(row)
        
        df_main = pd.DataFrame(rows)
        
        # Criar arquivo Excel com múltiplas abas
        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            
            # Aba 1: Todos os dados
            df_main.to_excel(writer, sheet_name='Todos os Repositórios', index=False)
            
            # Aba 2: Top Stars
            df_top_stars = df_main.nlargest(50, 'stars')[
                ['repository', 'language', 'stars', 'forks', 'total_commits', 'has_cicd', 'cicd_tools']
            ]
            df_top_stars.to_excel(writer, sheet_name='Top 50 Stars', index=False)
            
            # Aba 3: Top Commits
            df_top_commits = df_main.nlargest(50, 'total_commits')[
                ['repository', 'language', 'total_commits', 'total_contributors', 'stars', 'has_cicd']
            ]
            df_top_commits.to_excel(writer, sheet_name='Top 50 Commits', index=False)
            
            # Aba 4: Repositórios com CI/CD
            df_with_cicd = df_main[df_main['has_cicd'] == True].copy()
            df_with_cicd = df_with_cicd.sort_values('stars', ascending=False)
            df_with_cicd.to_excel(writer, sheet_name='Com CI-CD', index=False)
            
            # Aba 5: Repositórios sem CI/CD
            df_without_cicd = df_main[df_main['has_cicd'] == False].copy()
            df_without_cicd = df_without_cicd.sort_values('stars', ascending=False)
            df_without_cicd.to_excel(writer, sheet_name='Sem CI-CD', index=False)
            
            # Aba 6: Por Linguagem
            lang_summary = df_main.groupby('language').agg({
                'repository': 'count',
                'stars': ['sum', 'mean', 'max'],
                'forks': ['sum', 'mean'],
                'total_commits': ['sum', 'mean'],
                'has_cicd': 'sum',
                'total_files': 'sum',
                'total_language_files': 'sum',
                'repository_size_mb': 'sum'
            }).round(2)
            
            lang_summary.columns = [
                'total_repos', 
                'total_stars', 'avg_stars', 'max_stars',
                'total_forks', 'avg_forks',
                'total_commits', 'avg_commits',
                'repos_with_cicd',
                'total_files',
                'total_language_files',
                'total_size_mb'
            ]
            lang_summary['cicd_percentage'] = (
                (lang_summary['repos_with_cicd'] / lang_summary['total_repos'] * 100).round(2)
            )
            lang_summary = lang_summary.sort_values('total_repos', ascending=False)
            lang_summary.to_excel(writer, sheet_name='Por Linguagem')
            
            # Aba 7: Métricas de Features
            df_features = df_main[
                ['repository', 'language', 'feature_files_dataset', 'total_feature_files', 
                 'feature_files_match', 'has_cicd']
            ].copy()
            df_features['difference'] = df_features['total_feature_files'] - df_features['feature_files_dataset']
            df_features = df_features.sort_values('total_feature_files', ascending=False)
            df_features.to_excel(writer, sheet_name='Features', index=False)
            
            # Aba 8: Ferramentas CI/CD
            cicd_tools_data = []
            for result in self.results:
                cicd = result.get('cicd', {})
                if cicd.get('has_cicd'):
                    for tool in cicd.get('cicd_tools', []):
                        cicd_tools_data.append({
                            'repository': result.get('repository'),
                            'language': result.get('language'),
                            'tool': tool,
                            'stars': result.get('github', {}).get('stars', 0)
                        })
            
            if cicd_tools_data:
                df_cicd_tools = pd.DataFrame(cicd_tools_data)
                df_cicd_tools = df_cicd_tools.sort_values(['tool', 'stars'], ascending=[True, False])
                df_cicd_tools.to_excel(writer, sheet_name='Ferramentas CI-CD', index=False)
            
            # Aba 9: Estatísticas Gerais
            stats_data = {
                'Métrica': [
                    'Total de Repositórios',
                    'Repositórios com CI/CD',
                    'Repositórios sem CI/CD',
                    'Percentual com CI/CD',
                    'Total de Stars',
                    'Total de Forks',
                    'Total de Commits',
                    'Total de Feature Files (Dataset)',
                    'Total de Feature Files (Local)',
                    'Média de Stars',
                    'Média de Commits',
                    'Tamanho Total (GB)'
                ],
                'Valor': [
                    len(df_main),
                    df_main['has_cicd'].sum(),
                    (~df_main['has_cicd']).sum(),
                    f"{(df_main['has_cicd'].sum() / len(df_main) * 100):.2f}%",
                    df_main['stars'].sum(),
                    df_main['forks'].sum(),
                    df_main['total_commits'].sum(),
                    df_main['feature_files_dataset'].sum(),
                    df_main['total_feature_files'].sum(),
                    f"{df_main['stars'].mean():.2f}",
                    f"{df_main['total_commits'].mean():.2f}",
                    f"{df_main['repository_size_gb'].sum():.2f}"
                ]
            }
            df_stats = pd.DataFrame(stats_data)
            df_stats.to_excel(writer, sheet_name='Estatísticas Gerais', index=False)
        
        print(f"✅ Planilha Excel salva: {output_file}")
    
    def generate_filtered_gwt_dataset(
        self, 
        output_file: str = "GivenWhenThen_filtered.json",
        filter_criteria: Dict = None
    ) -> None:
        """
        Gera versão filtrada do dataset GivenWhenThen baseado em critérios
        
        Args:
            output_file: Arquivo de saída
            filter_criteria: Dicionário com critérios de filtro
                Exemplo: {'has_cicd': True, 'min_stars': 100}
        """
        if not self.gwt_data:
            print("⚠️  Dataset GivenWhenThen não carregado. Especifique o caminho no construtor.")
            return
        
        print(f"🔍 Filtrando dataset GivenWhenThen...")
        
        # Critérios padrão: apenas repositórios com CI/CD
        if filter_criteria is None:
            filter_criteria = {'has_cicd': True}
        
        # Criar mapa de repositórios que atendem aos critérios
        valid_repos = set()
        
        for result in self.results:
            repo_name = result.get('repository')
            github = result.get('github', {})
            cicd = result.get('cicd', {})
            
            # Verificar cada critério
            passes_filter = True
            
            # CI/CD
            if 'has_cicd' in filter_criteria:
                if cicd.get('has_cicd') != filter_criteria['has_cicd']:
                    passes_filter = False
            
            # Stars mínimos
            if 'min_stars' in filter_criteria:
                stars = github.get('stars', 0) or 0
                if stars < filter_criteria['min_stars']:
                    passes_filter = False
            
            # Stars máximos
            if 'max_stars' in filter_criteria:
                stars = github.get('stars', 0) or 0
                if stars > filter_criteria['max_stars']:
                    passes_filter = False
            
            # Commits mínimos
            if 'min_commits' in filter_criteria:
                commits = github.get('total_commits', 0) or 0
                if commits < filter_criteria['min_commits']:
                    passes_filter = False
            
            # Contributors mínimos
            if 'min_contributors' in filter_criteria:
                contributors = github.get('total_contributors', 0) or 0
                if contributors < filter_criteria['min_contributors']:
                    passes_filter = False
            
            # Linguagem específica
            if 'language' in filter_criteria:
                if result.get('language') != filter_criteria['language']:
                    passes_filter = False
            
            # Ferramentas CI/CD específicas
            if 'cicd_tools' in filter_criteria:
                required_tools = filter_criteria['cicd_tools']
                if isinstance(required_tools, str):
                    required_tools = [required_tools]
                
                repo_tools = cicd.get('cicd_tools', [])
                if not any(tool in repo_tools for tool in required_tools):
                    passes_filter = False
            
            if passes_filter:
                valid_repos.add(repo_name)
        
        # Filtrar dataset GWT
        filtered_gwt = [
            entry for entry in self.gwt_data 
            if entry['repository'] in valid_repos
        ]
        
        # Salvar dataset filtrado
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(filtered_gwt, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Dataset filtrado salvo: {output_file}")
        print(f"   • Total original: {len(self.gwt_data)} entradas")
        print(f"   • Total filtrado: {len(filtered_gwt)} entradas")
        print(f"   • Repositórios únicos filtrados: {len(valid_repos)}")
        print(f"   • Critérios aplicados: {filter_criteria}")
    
    def generate_cicd_report(self, output_file: str = "cicd_report.csv") -> None:
        """Gera CSV focado em CI/CD"""
        rows = []
        
        for result in self.results:
            cicd = result.get('cicd', {})
            
            if cicd.get('has_cicd'):
                for cicd_file in cicd.get('cicd_files', []):
                    row = {
                        'repository': result.get('repository'),
                        'language': result.get('language'),
                        'cicd_tool': cicd_file.get('tool'),
                        'cicd_path': cicd_file.get('path'),
                        'cicd_type': cicd_file.get('type'),
                        'workflow_files': ', '.join(cicd_file.get('files', [])) if cicd_file.get('type') == 'directory' else ''
                    }
                    rows.append(row)
        
        df = pd.DataFrame(rows)
        df.to_csv(output_file, index=False, encoding='utf-8')
        print(f"✅ Relatório CI/CD salvo: {output_file}")
    
    def generate_features_report(self, output_file: str = "features_report.csv") -> None:
        """Gera CSV focado em arquivos .feature"""
        rows = []
        
        for result in self.results:
            row = {
                'repository': result.get('repository'),
                'language': result.get('language'),
                'feature_files_dataset': result.get('feature_files_from_dataset'),
                'total_feature_files': result.get('total_feature_files'),
                'match': result.get('feature_files_from_dataset') == result.get('total_feature_files'),
            }
            rows.append(row)
        
        df = pd.DataFrame(rows)
        df.to_csv(output_file, index=False, encoding='utf-8')
        print(f"✅ Relatório de Features salvo: {output_file}")
    
    def generate_statistics_report(self, output_file: str = "statistics_report.txt") -> None:
        """Gera relatório textual com estatísticas"""
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("RELATÓRIO DE ESTATÍSTICAS - ANÁLISE DE REPOSITÓRIOS\n")
            f.write("="*80 + "\n\n")
            
            # Metadados
            f.write("INFORMAÇÕES DA ANÁLISE\n")
            f.write("-"*80 + "\n")
            f.write(f"Início: {self.metadata.get('analysis_start')}\n")
            f.write(f"Fim: {self.metadata.get('analysis_end')}\n")
            f.write(f"Duração: {self.metadata.get('duration_seconds', 0):.2f} segundos\n")
            f.write(f"Total analisado: {self.metadata.get('total_repositories_analyzed')}\n\n")
            
            # Estatísticas por linguagem
            f.write("DISTRIBUIÇÃO POR LINGUAGEM\n")
            f.write("-"*80 + "\n")
            lang_dist = {}
            for result in self.results:
                lang = result.get('language')
                lang_dist[lang] = lang_dist.get(lang, 0) + 1
            
            for lang, count in sorted(lang_dist.items(), key=lambda x: x[1], reverse=True):
                f.write(f"{lang}: {count} repositórios\n")
            f.write("\n")
            
            # CI/CD
            f.write("ESTATÍSTICAS DE CI/CD\n")
            f.write("-"*80 + "\n")
            with_cicd = sum(1 for r in self.results if r.get('cicd', {}).get('has_cicd'))
            f.write(f"Repositórios com CI/CD: {with_cicd}\n")
            f.write(f"Repositórios sem CI/CD: {len(self.results) - with_cicd}\n")
            f.write(f"Percentual com CI/CD: {(with_cicd/len(self.results)*100):.2f}%\n\n")
            
            # CI/CD por linguagem
            f.write("CI/CD POR LINGUAGEM\n")
            f.write("-"*80 + "\n")
            lang_cicd = {}
            for result in self.results:
                lang = result.get('language')
                has_cicd = result.get('cicd', {}).get('has_cicd', False)
                
                if lang not in lang_cicd:
                    lang_cicd[lang] = {'with_cicd': 0, 'without_cicd': 0, 'total': 0}
                
                lang_cicd[lang]['total'] += 1
                if has_cicd:
                    lang_cicd[lang]['with_cicd'] += 1
                else:
                    lang_cicd[lang]['without_cicd'] += 1
            
            for lang in sorted(lang_cicd.keys()):
                stats = lang_cicd[lang]
                percentage = (stats['with_cicd'] / stats['total'] * 100) if stats['total'] > 0 else 0
                f.write(f"{lang}:\n")
                f.write(f"  Total: {stats['total']}\n")
                f.write(f"  Com CI/CD: {stats['with_cicd']} ({percentage:.1f}%)\n")
                f.write(f"  Sem CI/CD: {stats['without_cicd']}\n")
            f.write("\n")
            
            # Ferramentas CI/CD
            f.write("FERRAMENTAS CI/CD MAIS USADAS\n")
            f.write("-"*80 + "\n")
            tools_count = {}
            for result in self.results:
                tools = result.get('cicd', {}).get('cicd_tools', [])
                for tool in tools:
                    tools_count[tool] = tools_count.get(tool, 0) + 1
            
            for tool, count in sorted(tools_count.items(), key=lambda x: x[1], reverse=True):
                f.write(f"{tool}: {count} repositórios\n")
            f.write("\n")
            
            # Features
            f.write("ESTATÍSTICAS DE ARQUIVOS .FEATURE\n")
            f.write("-"*80 + "\n")
            total_dataset = sum(r.get('feature_files_from_dataset', 0) for r in self.results)
            total_local = sum(r.get('total_feature_files', 0) for r in self.results)
            matches = sum(1 for r in self.results 
                         if r.get('feature_files_from_dataset') == r.get('total_feature_files'))
            
            f.write(f"Total no dataset: {total_dataset}\n")
            f.write(f"Total encontrado localmente: {total_local}\n")
            f.write(f"Correspondências: {matches}\n")
            f.write(f"Divergências: {len(self.results) - matches}\n")
            f.write(f"Média por repositório (dataset): {total_dataset/len(self.results):.2f}\n")
            f.write(f"Média por repositório (local): {total_local/len(self.results):.2f}\n\n")
            
            # Arquivos
            f.write("ESTATÍSTICAS DE ARQUIVOS\n")
            f.write("-"*80 + "\n")
            total_files = sum(r.get('total_files', 0) for r in self.results)
            total_language_files = sum(r.get('total_language_files', 0) for r in self.results)
            
            f.write(f"Total de arquivos: {total_files:,}\n")
            f.write(f"Total de arquivos da linguagem principal: {total_language_files:,}\n")
            f.write(f"Média de arquivos por repositório: {total_files/len(self.results):.2f}\n")
            f.write(f"Média de arquivos da linguagem por repositório: {total_language_files/len(self.results):.2f}\n\n")
            
            # Tamanho
            f.write("ESTATÍSTICAS DE TAMANHO\n")
            f.write("-"*80 + "\n")
            total_size_bytes = sum(r.get('repository_size_bytes', 0) for r in self.results)
            total_size_gb = total_size_bytes / (1024 ** 3)
            f.write(f"Tamanho total: {total_size_gb:.2f} GB ({total_size_bytes:,} bytes)\n")
            f.write(f"Tamanho médio por repositório: {total_size_gb/len(self.results):.2f} GB\n\n")
            
            # Top repositórios
            f.write("TOP 10 REPOSITÓRIOS POR ESTRELAS\n")
            f.write("-"*80 + "\n")
            sorted_by_stars = sorted(
                [r for r in self.results if r.get('github', {}).get('stars') is not None],
                key=lambda x: x.get('github', {}).get('stars', 0),
                reverse=True
            )[:10]
            
            for i, repo in enumerate(sorted_by_stars, 1):
                stars = repo.get('github', {}).get('stars', 0)
                f.write(f"{i}. {repo['repository']}: {stars:,} estrelas\n")
            f.write("\n")
            
            # Top repositórios por commits
            f.write("TOP 10 REPOSITÓRIOS POR COMMITS\n")
            f.write("-"*80 + "\n")
            sorted_by_commits = sorted(
                [r for r in self.results if r.get('github', {}).get('total_commits') is not None],
                key=lambda x: x.get('github', {}).get('total_commits', 0),
                reverse=True
            )[:10]
            
            for i, repo in enumerate(sorted_by_commits, 1):
                commits = repo.get('github', {}).get('total_commits', 0)
                f.write(f"{i}. {repo['repository']}: {commits:,} commits\n")
            f.write("\n")
            
            f.write("="*80 + "\n")
        
        print(f"✅ Relatório de estatísticas salvo: {output_file}")
    
    def generate_all_reports(
        self, 
        output_dir: str = "reports",
        generate_filtered_datasets: bool = True
    ) -> None:
        """Gera todos os relatórios"""
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        print(f"\n📊 Gerando relatórios em: {output_path.absolute()}\n")
        
        # Relatórios básicos
        self.generate_csv_summary(str(output_path / "summary_report.csv"))
        self.generate_cicd_report(str(output_path / "cicd_report.csv"))
        self.generate_features_report(str(output_path / "features_report.csv"))
        self.generate_statistics_report(str(output_path / "statistics_report.txt"))
        
        # Planilha Excel com métricas
        self.generate_excel_metrics(str(output_path / "metrics_report.xlsx"))
        
        # Datasets filtrados
        if generate_filtered_datasets and self.gwt_data:
            print(f"\n📁 Gerando datasets filtrados...\n")
            
            # Filtro 1: Repositórios com CI/CD
            self.generate_filtered_gwt_dataset(
                output_file=str(output_path / "GivenWhenThen_with_cicd.json"),
                filter_criteria={'has_cicd': True}
            )
            
            # Filtro 2: Repositórios sem CI/CD
            self.generate_filtered_gwt_dataset(
                output_file=str(output_path / "GivenWhenThen_without_cicd.json"),
                filter_criteria={'has_cicd': False}
            )
            
            # Filtro 3: Repositórios populares com CI/CD (>100 stars)
            self.generate_filtered_gwt_dataset(
                output_file=str(output_path / "GivenWhenThen_popular_with_cicd.json"),
                filter_criteria={'has_cicd': True, 'min_stars': 100}
            )
            
            # Filtro 4: Repositórios com GitHub Actions
            self.generate_filtered_gwt_dataset(
                output_file=str(output_path / "GivenWhenThen_github_actions.json"),
                filter_criteria={'has_cicd': True, 'cicd_tools': 'github_actions'}
            )
        
        print(f"\n✨ Todos os relatórios foram gerados com sucesso!")


def main():
    """Função principal para gerar relatórios"""
    import sys
    
    if len(sys.argv) < 2:
        print("Uso: python generate_reports.py <caminho_para_analysis-of-metrics.json> [caminho_para_GivenWhenThen.json]")
        print("Exemplo: python generate_reports.py output/analysis-of-metrics.json data/GivenWhenThen.json")
        return
    
    results_file = sys.argv[1]
    gwt_file = sys.argv[2] if len(sys.argv) > 2 else None
    
    if not Path(results_file).exists():
        print(f"❌ Arquivo não encontrado: {results_file}")
        return
    
    if gwt_file and not Path(gwt_file).exists():
        print(f"⚠️  Arquivo GWT não encontrado: {gwt_file}")
        print("   Continuando sem geração de datasets filtrados...")
        gwt_file = None
    
    generator = ReportGenerator(results_file, gwt_file)
    generator.generate_all_reports()


if __name__ == "__main__":
    main()