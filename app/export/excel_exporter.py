import pandas as pd
from sqlalchemy.orm import Session
from datetime import datetime
import logging
from pathlib import Path
from app.database.db import Estabelecimento

logger = logging.getLogger(__name__)

class ExcelExporter:
    def __init__(self, output_dir: str = "data"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

    def exportar_dados(
        self,
        db: Session,
        cidade: str = None,
        comunidade: str = None,
        palavra_chave: str = None
    ) -> str:
        """
        Exportar estabelecimentos para Excel
        """
        try:
            # Construir query
            query = db.query(Estabelecimento)
            
            if palavra_chave:
                query = query.filter(Estabelecimento.palavra_chave == palavra_chave)
            if cidade:
                query = query.filter(Estabelecimento.cidade == cidade)
            if comunidade:
                query = query.filter(Estabelecimento.comunidade == comunidade)
            
            estabelecimentos = query.all()
            
            if not estabelecimentos:
                logger.warning("Nenhum estabelecimento encontrado para exportar")
                return None
            
            # Converter para dicionários
            dados = [est.to_dict() for est in estabelecimentos]
            
            # Criar DataFrame
            df = pd.DataFrame(dados)
            
            # Renomear colunas para português
            colunas_renomeadas = {
                "id": "ID",
                "nome": "Nome",
                "telefone": "Telefone",
                "endereco": "Endereço",
                "cidade": "Cidade",
                "comunidade": "Comunidade",
                "pais": "País",
                "website": "Website",
                "email": "Email",
                "horario": "Horário",
                "rating": "Rating",
                "reviews": "Avaliações",
                "tipo": "Tipo",
                "latitude": "Latitude",
                "longitude": "Longitude",
                "google_maps_url": "URL Google Maps",
                "observacoes": "Observações",
                "data_scraping": "Data do Scraping",
                "palavra_chave": "Palavra-chave",
            }
            
            df = df.rename(columns=colunas_renomeadas)
            
            # Ordenar colunas
            ordem_colunas = [
                "ID", "Nome", "Telefone", "Email", "Website",
                "Endereço", "Cidade", "Comunidade", "País",
                "Horário", "Rating", "Avaliações", "Tipo",
                "Latitude", "Longitude",
                "URL Google Maps", "Observações",
                "Data do Scraping", "Palavra-chave"
            ]
            
            # Manter apenas colunas que existem
            ordem_colunas = [col for col in ordem_colunas if col in df.columns]
            df = df[ordem_colunas]
            
            # Gerar nome do arquivo
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            filtro_nome = []
            if palavra_chave:
                filtro_nome.append(palavra_chave.replace(" ", "_"))
            if cidade:
                filtro_nome.append(cidade.replace(" ", "_"))
            if comunidade:
                filtro_nome.append(comunidade.replace(" ", "_"))
            
            filtro_str = "_".join(filtro_nome) if filtro_nome else "todos"
            filename = f"leads_{filtro_str}_{timestamp}.xlsx"
            filepath = self.output_dir / filename
            
            # Salvar em Excel com formatação
            with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Leads', index=False)
                
                # Formatação básica
                workbook = writer.book
                worksheet = writer.sheets['Leads']
                
                # Ajustar largura das colunas
                for column in worksheet.columns:
                    max_length = 0
                    column_letter = column[0].column_letter
                    
                    for cell in column:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(cell.value)
                        except:
                            pass
                    
                    adjusted_width = min(max_length + 2, 50)
                    worksheet.column_dimensions[column_letter].width = adjusted_width
                
                # Congelar primeira linha (cabeçalho)
                worksheet.freeze_panes = 'A2'
            
            logger.info(f"Arquivo exportado: {filepath}")
            return str(filepath)
        
        except Exception as e:
            logger.error(f"Erro ao exportar Excel: {e}")
            return None

    def exportar_csv(
        self,
        db: Session,
        cidade: str = None,
        comunidade: str = None,
        palavra_chave: str = None
    ) -> str:
        """
        Exportar estabelecimentos para CSV
        """
        try:
            query = db.query(Estabelecimento)
            
            if palavra_chave:
                query = query.filter(Estabelecimento.palavra_chave == palavra_chave)
            if cidade:
                query = query.filter(Estabelecimento.cidade == cidade)
            if comunidade:
                query = query.filter(Estabelecimento.comunidade == comunidade)
            
            estabelecimentos = query.all()
            
            if not estabelecimentos:
                return None
            
            dados = [est.to_dict() for est in estabelecimentos]
            df = pd.DataFrame(dados)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filtro_nome = []
            
            if palavra_chave:
                filtro_nome.append(palavra_chave.replace(" ", "_"))
            if cidade:
                filtro_nome.append(cidade.replace(" ", "_"))
            
            filtro_str = "_".join(filtro_nome) if filtro_nome else "todos"
            filename = f"leads_{filtro_str}_{timestamp}.csv"
            filepath = self.output_dir / filename
            
            df.to_csv(filepath, index=False, encoding='utf-8-sig')
            
            logger.info(f"CSV exportado: {filepath}")
            return str(filepath)
        
        except Exception as e:
            logger.error(f"Erro ao exportar CSV: {e}")
            return None
