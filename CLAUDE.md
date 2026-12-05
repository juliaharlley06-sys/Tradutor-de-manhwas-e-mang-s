# Tradutor de Manhwas e Mangás

Instruções do projeto para o Claude Code. Este arquivo é lido automaticamente no início de cada sessão.

## Visão geral

Aplicativo para baixar, importar, traduzir e editar mangás e manhwas, automatizando a tradução de capítulos para o português brasileiro.

Objetivo: oferecer uma tradução completa preservando ao máximo a arte original, a organização dos quadros, os balões de fala e a diagramação das páginas.

## Fluxo principal

Importação → OCR → Tradução com IA → Limpeza (inpainting) → Inserção do texto traduzido → Revisão → Exportação

## Funcionalidades

### Importação de capítulos
- Importar capítulos de arquivos CBZ, ZIP, PDF, PNG, JPEG e pastas de imagens.
- Permitir inserir URLs de páginas de capítulos em fontes externas.
- Extrair e organizar as imagens automaticamente.
- Preservar a ordem original das páginas.
- Permitir visualizar o capítulo antes de iniciar a tradução.

### Reconhecimento de texto (OCR)
- Identificar os textos presentes nas imagens.
- Reconhecer vários idiomas, especialmente coreano, japonês, chinês e inglês.
- Detectar textos dentro e fora dos balões de fala.
- Identificar a posição e a área ocupada por cada texto.
- Manter a associação entre cada texto e sua página.

### Tradução com inteligência artificial
- Traduzir automaticamente os textos identificados para português brasileiro.
- Manter consistência na tradução de nomes, expressões e termos recorrentes.
- Adaptar expressões idiomáticas sem perder o significado.

### Limpeza das imagens
- Remover os textos originais das páginas.
- Reconstruir o fundo das áreas apagadas por inpainting.
- Preservar ilustrações, personagens, cenários e elementos gráficos.
- Evitar alterações desnecessárias na arte original.

### Inserção dos textos traduzidos
- Inserir as traduções nas posições correspondentes aos textos originais.
- Ajustar automaticamente fonte, tamanho, alinhamento e espaçamento.
- Adaptar o texto ao espaço disponível em cada balão, sem ultrapassar seus limites.
- Reproduzir fontes, tamanhos, cores e estilos iguais aos do original.

### Exportação
- Exportar capítulos traduzidos em CBZ ou PDF.
- Preservar a resolução e a qualidade das imagens.
- Manter a ordem original das páginas.
- Organizar os arquivos por obra e capítulo.

### Interface e experiência de uso
- Interface moderna, intuitiva e organizada, com navegação simples.
- Biblioteca para organizar os mangás e manhwas importados.
- Área de visualização das páginas.
- Painel de tradução e revisão.
- Indicadores de progresso durante o processamento.

## Stack e tecnologias

Aplicação **web local**: o backend roda na máquina do usuário e a interface abre no navegador. Não há servidor na nuvem nem contas de usuário.

### Backend (Python)
- **API:** FastAPI + Uvicorn.
- **Progresso em tempo real:** WebSocket (ou SSE) para os indicadores de processamento.
- **Banco de dados:** SQLite com SQLAlchemy (biblioteca, obras, capítulos, páginas, textos, glossário).
- **Importação:** `zipfile` (CBZ/ZIP), PyMuPDF (PDF), Pillow (imagens), httpx + BeautifulSoup (URLs externas).
- **Detecção de texto e balões:** modelo de detecção para quadrinhos (ex.: comic-text-detector), com OpenCV para pós-processamento.
- **OCR:** manga-ocr para japonês; PaddleOCR para coreano, chinês e inglês.
- **Tradução:** API de um modelo de IA (padrão: Claude), com glossário por obra para manter nomes e termos consistentes.
- **Inpainting:** LaMa; OpenCV `inpaint` como alternativa leve.
- **Renderização do texto:** Pillow, com quebra de linha e ajuste de fonte ao espaço do balão.
- **Exportação:** `zipfile` (CBZ) e PyMuPDF/Pillow (PDF).

### Frontend (React)
- React + TypeScript com Vite.
- Tailwind CSS para o estilo.
- TanStack Query para as chamadas à API.
- Konva (react-konva) para o editor de páginas: visualizar, mover e editar caixas de texto sobre a imagem.

## Estrutura de pastas

Proposta inicial; ajustar conforme o projeto crescer.

```
backend/
  app/
    api/          # rotas FastAPI
    core/         # configuração, banco de dados
    models/       # modelos SQLAlchemy e schemas Pydantic
    pipeline/     # importacao, deteccao, ocr, traducao, inpainting, renderizacao, exportacao
    services/     # orquestração das etapas e fila de processamento
  tests/
frontend/
  src/
    pages/        # Biblioteca, Visualizador, Editor/Revisão
    components/
    api/          # cliente da API
data/             # biblioteca local (originais, páginas processadas, exportações) — fora do git
```

## Comandos

Ambiente: Windows, Python 3.12, Node LTS. Rodar backend e frontend em terminais separados.

Backend (dentro de `backend/`):
- Criar o venv (uma vez): `py -3.12 -m venv .venv`
- Instalar dependências: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
- Rodar (porta 8000): `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
- Testes: `.\.venv\Scripts\python.exe -m pytest`

Frontend (dentro de `frontend/`):
- Instalar dependências: `npm install`
- Rodar (http://localhost:5173): `npm run dev` — o Vite encaminha `/api` para o backend.
- Build e checagem de tipos: `npm run build`

## Como as partes já prontas funcionam

- **Biblioteca:** obras → capítulos → páginas, no SQLite em `data/biblioteca.db`. As imagens originais ficam em `data/obras/<obra>/capitulos/<capitulo>/originais/0001.png…`, com os mesmos bytes recebidos (nunca recomprimir). Rotas em `backend/app/api/biblioteca.py`.
- **Importação por arquivo** (`backend/app/pipeline/importacao.py`): CBZ/ZIP/PDF/imagens/pasta; ordem natural pelo nome (2 antes de 10). Em PDF, página que é uma imagem inteira é extraída sem perda; o resto é renderizado a 200 dpi.
- **Importação por link** (`backend/app/pipeline/download_url.py`): um link de página HTML (procura as `<img>`, inclusive lazy-load, baixa com `Referer` e descarta logos/anúncios pela largura) ou links diretos de imagens/CBZ/ZIP/PDF. Roda como tarefa em segundo plano (`backend/app/services/tarefas.py`, só em memória), consultada por `GET /api/tarefas/{id}`. Não funciona em sites que montam as páginas só com JavaScript, exigem login ou bloqueiam downloads — nesses casos, orientar a salvar as imagens e importar por arquivo.
- **OCR** (`backend/app/pipeline/ocr.py`): RapidOCR com ONNX na CPU (leve para os 8 GB de RAM da máquina). Detecção PP-OCRv6 para todos os idiomas; leitura PP-OCRv6 para ja/zh/en e PP-OCRv5 coreano para ko. O classificador de rotação fica **desligado** (`use_cls: False`), porque estragava frases curtas. Páginas altas (tiras de manhwa) são lidas em faixas sobrepostas, e as linhas repetidas são removidas. As linhas são agrupadas em **blocos** (balões) e ordenadas: direita→esquerda no japonês, esquerda→direita nos outros. Só um motor fica carregado por vez, e uma leitura roda por vez (`leitor.trava`). Os modelos são baixados na primeira vez de cada idioma. Leitura de capítulo: tarefa em `backend/app/services/leitura.py`. Rotas de revisão em `backend/app/api/textos.py`. Um teste usa OCR real (balão coreano) e é pulado sem internet/modelos. manga-ocr ficou de reserva, caso o japonês real saia ruim (pesa mais: precisa de torch).
- **Migração do banco:** `migrar()` em `backend/app/core/db.py` adiciona colunas novas a bancos antigos (o SQLite não faz isso sozinho com `create_all`). Coluna nova numa tabela existente → registrar ali.
- **Testes** usam uma pasta de dados temporária (`backend/tests/conftest.py`) e um site falso (`httpx.MockTransport`), sem internet.

## Segredos

- Chaves de API (ex.: do serviço de tradução) ficam em `backend/.env`, que nunca deve ir para o git.

## Regras e convenções

- Idioma das respostas, da interface e da documentação: português do Brasil.
- Tarefas visuais e de interface (telas, cores, layout, componentes) vão para o agente `designer` (`.claude/agents/designer.md`), que segue as referências pessoais em `design/referencias/`.
- Nunca alterar a arte original além das áreas de texto; toda edição deve ser não destrutiva (manter as imagens originais intactas).
- Preservar sempre a ordem das páginas em todas as etapas.
<!-- Estilo de código, nomes, padrões de commit, o que evitar. -->
