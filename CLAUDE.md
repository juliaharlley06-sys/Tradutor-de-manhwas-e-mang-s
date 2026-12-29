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
    pipeline/     # importacao, download_url, ocr, ordem_leitura, traducao (Claude), ia_local (tradutor do computador), preparo,
                  # portugues, marcas, conferencia, personagens, falas_curtas, correcao_ocr, dicionario, glossario_auto, lote,
                  # limpeza (inpainting), insercao (letreiramento)
    assets/       # arquivos que vão junto com o app (ex.: fontes, com a licença ao lado)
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

Como a usuária abre o app (ela não quer janelas pretas):
- **Atalho da Área de Trabalho** ("Tradutor de Manhwas") → `backend\.venv\Scripts\pythonw.exe Tradutor.pyw`. Sem janela nenhuma: prepara as peças só quando `requirements.txt`/`package*.json` mudam (marca em `data/lancador.json`), liga o backend (127.0.0.1:8000) e o Vite (localhost:5173, `node node_modules/vite/bin/vite.js`) escondidos, espera os dois responderem e abre o navegador. O Mochi fica na área de notificação (pystray): clique = abrir; botão direito → "Fechar o Tradutor" (pergunta antes se `GET /api/ocupado` diz que algo está rodando; a fila continua na próxima vez). Um só por vez (mutex); abrir de novo só abre o navegador. Se o app parar sozinho, o Mochi avisa e clicar nele liga de novo. Registros em `data/logs/` (backend, interface, preparar-*), erros em caixa de mensagem.
- `Abrir Tradutor.bat`: o mesmo com as janelas à vista (primeira vez, quando o venv ainda não existe, e para consertos).
- Testar o lançador só em outras portas: `TRADUTOR_PORTA_BACKEND`, `TRADUTOR_PORTA_INTERFACE` (o `vite.config.ts` lê a do backend), `TRADUTOR_DATA_DIR` temporária e `TRADUTOR_SEM_NAVEGADOR=1`.
- O app abre **só no próprio computador** (acesso pelo iPad/rede e site na internet foram desfeitos a pedido dela; não propor de novo sem ela pedir).

## Como as partes já prontas funcionam

- **Biblioteca:** obras → capítulos → páginas, no SQLite em `data/biblioteca.db`. As imagens originais ficam em `data/obras/<obra>/capitulos/<capitulo>/originais/0001.png…`, com os mesmos bytes recebidos (nunca recomprimir). Rotas em `backend/app/api/biblioteca.py`. `PATCH /api/capitulos/{id}` corrige número/título (409 se o número já existe; os arquivos ficam na pasta pelo id, nada muda no disco). A ordem dos capítulos (crescente/decrescente) é só da interface, guardada no navegador.
- **Capas** (a usuária quer capas que mostrem a obra/o capítulo, sem escolher à mão):
  - **Capítulo** (`pipeline/capas.py`, serviço `services/capas.py`): recorte 3:4 (360×480 JPEG em `.../capitulos/<cap>/capa.jpg`, `Capitulo.capa_arquivo`). Um detector de rostos de anime (`deepghs/anime_face_detection`, YOLOv8 nano ONNX, licença MIT, revisão fixa, 12 MB baixados na primeira vez para `data/modelos/anime_face_detection`; o OpenCV 5 não tem mais os detectores antigos) procura rostos em até 16 páginas (tiras altas em pedaços quase quadrados); fica o maior cujo recorte de cabeça e ombros cabe no quadrinho (calhas = faixas lisas da cor do fundo da página) e não pega balões (caixas de texto da leitura ou, sem leitura, branco puro liso). Sem rosto (ou sem o detector): a parte mais desenhada e colorida. Páginas repetidas em 3+ capítulos (propaganda ainda não marcada) ficam de fora. Gerada em segundo plano ao importar e, ao abrir o app, para os capítulos sem capa ou com `REGRA_CAPA` antiga (ou cuja página virou propaganda); ~15–30 s por capítulo, uma por vez. Até ficar pronta, a capa é a primeira página. Nos testes fica desligado (`TRADUTOR_SEM_AJUSTES`) e o detector é trocado por um falso.
  - **Obra:** a escolhida pela usuária (`POST/DELETE /api/obras/{id}/capa`, bytes como vieram em `data/obras/<obra>/capa.<ext>`, `Obra.capa_arquivo`, `ObraResumo.capa_personalizada`); senão a capa automática do primeiro capítulo. As URLs de capa levam `?v=` com a data do arquivo (cache longo no navegador).
- **Tempo estimado** (`services/tempo.py`): `CapituloResumo.segundos_estimados` e, na fila, `ItemDaFila.segundos_estimados` + `FilaOut.segundos_total`. Conta o que falta de cada etapa (megapixels das páginas para ler/limpar/colocar, com a página de mangá valendo por `LEITURA_DUPLA` na leitura; textos para traduzir, ou megapixels × textos por megapixel antes da leitura) × segundos por unidade, mais o tempo fixo de começar cada etapa. O "Processar capítulo" mede cada etapa (`tempo.medir`) e guarda a média (que começa nos números de `REFERENCIA`; a medida nova pesa 0,3, e menos num capítulo com pouco trabalho: `CAPITULO_COMUM`) em `configuracoes.json` → `tempos`. Cada tradutor tem a sua medida (`traducao_claude` e `traducao_<ia_local.MARCA>`: a do tradutor gratuito anterior não vale para o novo), e a vez em que o modelo é baixado não conta.
- **Importação por arquivo** (`backend/app/pipeline/importacao.py`): CBZ/ZIP/PDF/imagens/pasta; ordem natural pelo nome (2 antes de 10). Em PDF, página que é uma imagem inteira é extraída sem perda; o resto é renderizado a 200 dpi.
- **Importação por link** (`backend/app/pipeline/download_url.py`): um link de página HTML (procura as `<img>`, inclusive lazy-load, baixa com `Referer` e descarta logos/anúncios pela largura) ou links diretos de imagens/CBZ/ZIP/PDF. Roda como tarefa em segundo plano (`backend/app/services/tarefas.py`, só em memória), consultada por `GET /api/tarefas/{id}`. Não funciona em sites que montam as páginas só com JavaScript, exigem login ou bloqueiam downloads — nesses casos, orientar a salvar as imagens e importar por arquivo.
- **OCR** (`backend/app/pipeline/ocr.py`): RapidOCR com ONNX na CPU (leve para os 8 GB de RAM da máquina). Detecção PP-OCRv6 para todos os idiomas; leitura PP-OCRv6 para ja/zh/en e PP-OCRv5 coreano para ko. O classificador de rotação fica **desligado** (`use_cls: False`), porque estragava frases curtas. Páginas altas (tiras de manhwa) são lidas em faixas sobrepostas, e as linhas repetidas são removidas. As linhas próximas são agrupadas em **blocos** (balões). Só um motor fica carregado por vez, e uma leitura roda por vez (`leitor.trava`). Os modelos são baixados na primeira vez de cada idioma. Leitura de capítulo: tarefa em `backend/app/services/leitura.py`. Rotas de revisão em `backend/app/api/textos.py`. Um teste usa OCR real (balão coreano) e é pulado sem internet/modelos. manga-ocr ficou de reserva, caso o japonês real saia ruim (pesa mais: precisa de torch).
  - **Leitura dupla das páginas de mangá** (`juntar_leituras`): com letra miúda o leitor pulava linhas inteiras do balão ("OVER HERE!!" no lugar de "DON'T COME OVER HERE!!"), sobrava inglês na página e a tradução saía sem sentido. A página é lida no tamanho normal e ampliada até 2× (`ampliacao`, para a linha ter ~56 pontos), e em cada lugar fica a leitura melhor (`_lido`); entra também o que só uma delas viu. Medido em 8 páginas: 448 → 473 palavras. Custa 7–8 s por página. Linha mal lida com a altura de duas ("EVERYONE / IN THE DE-" virava só "EVERYONE") é relida de perto (`_separar_grudadas`). Nas tiras a letra já é grande e nada mudava: são lidas uma vez só.
  - **Ler de novo:** `ocr.REGRA_LEITURA` (gravada em `Pagina.regra_leitura`) sobe quando a leitura melhora; `capitulos.falta_ler` diz quais páginas já lidas valem uma leitura nova (nunca tiras, nem páginas em que a usuária mexeu, nem as traduzidas pelo Claude, que custariam dinheiro de novo).
  - **Confiança do texto** (`confianca_do_texto`): a da pior linha, mas com média ≥ `BEM_LIDO` vale a média: uma linha mal lida fazia do balão inteiro um "desenho", e a fala ficava em inglês.
  - **Um texto por balão** (`separar_baloes`): balões vizinhos ficam a poucos pixels (ou grudados), e há sons desenhados em cima da fala. Pela distância virava tudo um bloco só, com as linhas misturadas ("You Sus- should picious…"). Num balão o texto é empilhado, então o grupo é dividido quando as linhas têm outra inclinação (`OUTRA_INCLINACAO`), quando são duas colunas lado a lado, quando quase não têm largura em comum (`POUCA_LARGURA_EM_COMUM`: balões em diagonal) ou quando cada parte está centralizada num eixo bem longe do da outra (`OUTRO_EIXO`). Uma linha lida atravessando dois balões ("away such a you wore") é cortada no vão; a que só passa um pouquinho para o lado do vizinho fica inteira. Depois de cada divisão, o que não se toca mais (um som que só encostava na parte que saiu) vira outro texto. Limites medidos nos 8.480 blocos de 2+ linhas da biblioteca: 331 eram de balões diferentes. Os capítulos já lidos são separados ao abrir o app, usando o `linhas_json`.
  - **Ordem de leitura** (`pipeline/ordem_leitura.py`): de cima para baixo, e os que estão lado a lado, pelo sentido da leitura. O japonês e o mangá em inglês são lidos da direita para a esquerda; o resto, da esquerda para a direita. Numa obra em inglês, `e_manga` decide pelo capítulo (páginas em preto e branco que não são tiras), porque manhwa às vezes vem cortado em páginas curtas. Ordenar quadrinho por quadrinho, achando as bordas na imagem, foi medido e não melhorou a tradução.
- **Tradução com IA** (`backend/app/pipeline/traducao.py`, tarefa em `backend/app/services/traducao.py`, rotas em `backend/app/api/traducao.py`): Claude Opus 5.5 (`claude-opus-5-5`) pelo SDK `anthropic`, com streaming, `effort: medium`, resposta em JSON por esquema (`output_config.format`) e **fallback do servidor ligado** (`betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`). As instruções e o glossário vão no `system` com cache. O capítulo vai em partes de até 120 textos, na ordem de leitura, cada parte levando as últimas traduções como contexto. A IA devolve a tradução por id de bloco e sugere termos novos, que entram no glossário da obra com `origem="ia"`. Textos vazios e traduções corrigidas à mão (`traducao_editada`) nunca são mandados nem sobrescritos. O custo estimado aparece no fim da tarefa. Erros do SDK viram mensagens amigáveis (`_erro_amigavel`). Testes simulam o Claude; nenhum teste usa a API de verdade.
  - **Português do Brasil também no Claude:** as regras e o detector de `pipeline/portugues.py` (ver abaixo) valem para os dois tradutores, na hora de traduzir. As instruções (`INSTRUCOES`, texto fixo, então o cache continua) têm uma seção com as armadilhas de Portugal (tu → você, "estar a + infinitivo" → gerúndio, colocação de pronome, vocabulário e expressões) e os casos que dependem do contexto, que o Claude decide ("aborrecido" = chateado ou entediado, "secretária", "adorava" pedindo algo, "magoar"). Depois da resposta, `services/traducao._no_portugues_do_brasil` passa cada tradução por `abrasileirar` (termo do glossário que mudaria → fica o texto do Claude); o que `restos_de_portugal` ainda marca volta **uma vez** ao Claude num pedido curto (`montar_pedido_de_revisao`, mesmo `system`, diz o que soou de Portugal), e a resposta só fica se não for marcada (senão fica a versão das regras). O custo do pedido extra entra no custo estimado; se ele falhar, ficam as versões das regras.
- **Tradutor gratuito: I.A. de tradução no computador** (`backend/app/pipeline/ia_local.py`, `services/traducao._traduzir_com_ia`): a usuária não quer pagar nada por fora, então este é o tradutor que importa. Só existe um: ela quer "apenas o melhor", sem tradutor antigo de reserva. Hy-MT3 7B (Tencent, nov/2026, Apache 2.0), arquivo IQ3_M de 3,6 GB, no llama.cpp (`llama-server` Vulkan, versão fixa `b13759`), os dois com revisão fixa e conferidos por SHA-256, em `data/modelos/hy-mt3-7b/` na primeira vez (download continua de onde parou). Só Windows; nos testes fica desligado (`TRADUTOR_SEM_IA_LOCAL`) e é trocado por `tests/falsos.IAFalsa`.
  - **Como foi escolhido** (dez/2026, 203 falas reais em dois gabaritos: um de 105, usado nos ajustes, e um de 98 que ficou de fora; nota chrF): NLLB 57 e 60; TranslateGemma 4B 60; Hy-MT2 1.8B 65 e 65; Hy-MT3 1.8B 69 e 65; **Hy-MT3 7B 71 e 71**. Diferença menor que ~1 ponto não quer dizer nada: ler lado a lado. A versão menos comprimida (IQ4_XS, 4,2 GB) não cabe na placa, leva quase o dobro do tempo e empatou (72 e 68). Grupos de 10 falas: 71 e 71; de 6: 72 e 68; uma por uma: 71 e 69. Limites que continuam: gênero de quem fala, palavra de sentido raro.
  - **Trocar de modelo:** mudar as constantes do começo de `ia_local.py` e a `MARCA` (gravada em `Bloco.motor_traducao`), e pôr a pasta do antigo em `MODELOS_ANTIGOS` (é apagada do disco quando o novo liga). Com a marca nova, `manutencao.capitulos_a_refazer` põe na fila, "sem pressa", todos os capítulos feitos pelo anterior.
  - **Grupos de falas** (`_em_grupos`, `traduzir_juntas`): falas seguidas vão juntas num pedido, uma por linha (até `FALAS_POR_GRUPO`; o grupo não acaba no meio de uma frase). Sozinha, a fala que continua no balão seguinte ("BECAUSE OF THE WAR," + "MY FATHER WAS TROUBLED…") perdia o sentido. Se a resposta não vem com o mesmo número de linhas, cada fala vai sozinha.
  - **Contexto:** os grupos anteriores vão como conversa (falas → tradução), de 2 a 4, com a janela andando de 3 em 3 (`janela`) para o servidor reaproveitar o começo do pedido. Escrito dentro do pedido, o contexto era traduzido junto. Sem CAIXA ALTA e com os nomes do glossário. Só vai o que cabe em `CONTEXTO` (`que_cabem`): pedido maior é recusado pelo programa.
  - **Programa e memória:** ligado só durante a tarefa, em 127.0.0.1 com porta e senha sorteadas; `--device` obrigatório (senão divide o modelo com a placa integrada), `-cram 0` (o padrão guarda até 8 GB na memória) e `--load-mode none` (o padrão deixava uma cópia do modelo na memória do computador: sobravam 0,2 GB livres; assim sobram 2,7). O modelo inteiro usa ~3,7 GB da placa (GTX 1650 de 4 GB: ~1 s por texto; com 2,5 GB livres na placa, ~3×; só no processador, ~6×). `camadas_que_cabem` põe na placa o que a memória livre deixa (medida pelo `nvidia-smi`: o número do llama.cpp não conta os outros programas) e o resto vai no processador. Se faltar memória no meio (`ErrorOutOfDeviceMemory`, erro 500), o programa é ligado de novo com menos camadas e o pedido é repetido. Com `CONTEXTO` de 4096, um pedido comprido estourava a placa. Um "job" do Windows o fecha junto com o app. Registro em `data/logs/ia-local.log`.
  - **Conferente automático:** a tradução que sai com alerta, sinal de Portugal ou palavra que não existe (`conferencia.palavras_inventadas`: "AGARRER") é refeita sozinha, até três vezes (a última sem contexto), e fica a de melhor nota. Se nem assim sair, fica a tradução que já existia.
  - **Glossário** (`_GlossarioDaIA`): aplicado no texto original. O que fica igual vai com maiúscula, e aí ela não traduz; depois a minúscula volta ("um stalker"). "stalker" fica em inglês em qualquer obra (`_FICAM_EM_INGLES`), a menos que o glossário diga outra coisa; se ela traduzir mesmo assim, `devolver` põe de volta.
  - **Homem ou mulher** (`pipeline/personagens.py`): "Asahina-san" não diz, e o tradutor decidia fala por fala (nas 67 falas com nomes de um capítulo, 31 artigos certos e 10 errados; com a decisão tomada antes, 41 e 0). O app soma provas para cada nome do glossário que fica igual e só decide com folga (`VOTOS`, `MAIORIA`):
    - o original da obra inteira, mesmo o que falta traduzir (`ler`): "Lady Elena", "Mayumi-chan", e o primeiro "he"/"she" depois do nome, quando o nome é o assunto da frase (`PESO_DO_INGLES`; na biblioteca, 13 a 0, 7 a 0 e 9 a 1 para o lado certo). Pronome em qualquer lugar da fala não é prova ("Mayumi! He made me cry!"). Só com isso, os personagens principais das obras 1 e 4 já saem certos antes de traduzir;
    - o artigo que os tradutores de hoje puseram antes do nome (`anotar`), nos outros capítulos e, no fim, neste.

    A decisão vai no começo de todo pedido como uma fala já traduzida ("Asahina is a man." → "O Asahina é um homem."), o que acerta também os adjetivos; a fala que mesmo assim sai errada é refeita, e no último caso só o artigo é trocado (`acertar`). Quem só é decidido no fim do capítulo tem as falas diferentes refeitas ali (`_acertar_personagens`). Sobrenome de irmãos ("Jung Da-min", "Jung Da-seul") fica sem decisão, e "Mrs. Asahina" é outra pessoa. "homem" ou "mulher" na observação do termo, no Glossário, vale mais que tudo.
- **Antes e depois do tradutor gratuito:**
  - **preparo** (`pipeline/preparo.py`): honoríficos comuns protegidos (先輩 → Senpai; 형/오빠/언니/누나/선배 só quando aparecem sozinhos); CAIXA ALTA passada para frase normal e devolvida em maiúsculas; marcas d'água e créditos nem chegam ao tradutor.
  - **falas curtas** (`pipeline/falas_curtas.py`): em inglês, fala de verdade, mesmo curta ("YEAH!", "EXCUSE ME?!"), vai para o tradutor, que vê a cena; só interjeições e sons usam a lista pronta (em ja/ko a lista também tem falas curtas). Sons e interjeições iguais nas duas línguas ficam ("Ahaha", "Ugh"), e os que mudam são trocados mesmo esticados (`_INTERJEICOES`: "HUUUH?" → "HÃ?", "UM..." → "HUM...", que parecia o número); **onomatopeias e ações desenhadas** (`_SONS_EN`: "CLICK" → "CLIC", "Yawn" → "Bocejo", "SNUGGLE" → "SE ACONCHEGA") têm a sua lista, com repetição, a caixa de cada palavra e os pedaços mal lidos do mesmo som ("SNIFF SNIRN"); gagueira, reticências iniciais e pontuação são mantidas. Não vale se o glossário mexe no texto. A gagueira ("B-BUT", "WH-WHAT", "TH... THAT"; "S-RANK" não é) sai antes de traduzir e volta depois ("M-MAS EU"). Palavra cortada sozinha no balão: "WAI-" → "ESPE-" (`_CORTADAS`), e "TH-" ao lado de "THIS IS…" sai da tradução da palavra inteira, depois de todas as falas prontas (`_terminar_pedacos`: "IS-").
  - **erros de leitura** (`pipeline/correcao_ocr.py`, só inglês, com o dicionário `wordfreq` em `pipeline/dicionario.py`): palavra cortada no fim da linha ("neighbor- hood", "MAYUMI- CHAN" → "MAYUMI-CHAN"; gagueira "TO- TODAY" fica), palavras grudadas ("ANDI" → "AND I", "IDON'TWANT" → "I DON'T WANT"), "I" lido como número ("7 THINK", "WHEN1"), acento que o inglês não tem ("RÉAPER"), letras trocadas ("ENOLIGH" → "ENOUGH"). Só mexe em palavra rara quando o conserto dá palavras comuns (pedaço de 3 letras tem de ser dos mais usados: "TRISTANOS" virava "TRI STA NOS"), e nunca nas palavras do glossário; o texto guardado não muda.
  - **o que o tradutor inventa** (`conferencia`): frase a mais (`sem_o_inventado`: "ARE YOU ALRIGHT?" → "ESTÁ BEM? - SIM." vira "ESTÁ BEM?"; o ponto de "Srta." não acaba a frase), parênteses (`sem_parenteses_inventados`) e ponto final (`sem_ponto_inventado`) que o original não tem, palavra partida imitando gagueira (`sem_hifen_inventado`: "SENTI-MENTOS"). Som que nem o tradutor entendeu (`sem_sentido`: "hiy" → "oiy") fica no desenho. Reticências lidas pela metade voltam a ter três pontos (`reticencias`).
  - **ao pé da letra** (`conferencia.sem_pe_da_letra`): expressões que o modelo traduz palavra por palavra ("I wonder what he's doing" → "Será que sei o que ele está fazendo" vira "O que será que ele está fazendo"; "villa" é "casa de campo"). Expressão nova: um par na lista `_AO_PE_DA_LETRA` + teste.
  - **tratamentos** (`conferencia.tratamento_certo`): "Your Majesty" é sempre "Vossa Majestade" ("His Majesty", "Sua Majestade"), e "Lady Luce" fica "Lady Luce" (vinha "Senhora", "Senhorita", "Srta.").
- **Português do Brasil** (`backend/app/pipeline/portugues.py`, para os dois tradutores): `abrasileirar()` troca formas de Portugal pelas do Brasil e `restos_de_portugal()` acha o que ainda soa de lá. A usuária não confere as traduções (seria spoiler), então o app precisa garantir isso sozinho.
  - Só entram palavras sem outro sentido no Brasil: "metas", "falas" e "chamas" ficam de fora por serem substantivos. Formas de "tu" por regra, conferidas no dicionário (só troca se a forma antiga é rara e a nova é bem mais comum: "existe", "triste", "casas" nunca mudam). Palavra cuja troca muda o gênero (`_COM_GENERO`: "casa de banho" → "banheiro") leva o artigo junto. Pronome antes do auxiliar vai para depois dele ("não me vai beijar" → "não vai me beijar").
  - O detector marca palavra da lista, ênclise com te/lhe/vos, mesóclise, "estar a + infinitivo", expressões ("é suposto", "até ao", "o que se passa"…), "a + infinitivo" no lugar do gerúndio e verbo com "tu" que nenhuma troca pegou. Na escolha entre as tentativas, cada sinal tira `PESO_PORTUGAL` (0,6) da nota.
  - `tests/test_melhorias.py` (`FRASES_DO_BRASIL`, 118 frases, também em CAIXA ALTA) garante que português brasileiro bom não muda nem é marcado: regra nova que quebrar uma delas está errada.
  - Ao achar uma forma nova de Portugal: regra em `abrasileirar` + sinal no detector + teste + subir `REGRA_PORTUGUES` (as traduções já feitas são revistas ao abrir o app).
- **Glossário que aprende sozinho** (`pipeline/glossario_auto.py`, só obras em inglês, no tradutor gratuito): antes de traduzir, os nomes da obra entram como "fica igual" (`origem="auto"`). A melhor prova é o tratamento em 2+ textos ("VISCOUNT ASTUTO", "ASAHINA-SAN"); sem ele, só palavra que se repete, de frequência parecida em inglês e português (ou desconhecida nas duas), que aparece dentro de frases e não depois de "the/my". Não valem pedaço de palavra cortada, som, fala esticada nem texto ilegível: uma palavra errada ficaria em inglês na obra toda. O app **não** aprende mais termos traduzidos (o tradutor antigo aprendia errado: "Moving" → "Movendo"). Termos da usuária (`origem="usuaria"`) nunca são trocados; editar um termo automático o torna da usuária. `GET /api/glossarios` lista os glossários de todas as obras (página "Glossários").
  O tradutor padrão fica salvo em `data/configuracoes.json` (`motor_traducao`). Sem escolha salva, vale o Claude se houver chave, senão o gratuito. `POST /traduzir` aceita `motor` para uma vez só.
- **Conferência das traduções** (`backend/app/pipeline/conferencia.py`): toda tradução (Claude ou gratuita) grava em `Bloco.alertas_json` os sinais de que vale conferir: `ingles` (palavra ficou em inglês, decidido comparando a frequência em inglês e em português; nomes, "Lady"/"Sir" e palavras do glossário não contam; traz `palavras` para o atalho do glossário), `sobra` (pedaço em japonês/coreano sem traduzir), `a_mais` (inventou) e `a_menos` (pulou um pedaço). `BlocoOut.alertas` mostra os alertas só se o texto tem tradução, não foi conferido (`Bloco.conferido`) e será apagado; `CapituloResumo.textos_para_conferir` conta. **A interface não tem mais conferência manual** (a usuária não vai usar: a tela de revisão de textos e os avisos "Conferir" saíram); os alertas continuam servindo às decisões automáticas, e as rotas de textos do backend continuam existindo. Tradução nova que muda o texto zera `conferido`; corrigir à mão zera os alertas. `POST /traduzir` aceita `blocos` para traduzir de novo só alguns textos (usado depois de ensinar um termo no glossário).
- **Limpeza** (`backend/app/pipeline/limpeza.py`, tarefa em `backend/app/services/limpeza.py`, rotas em `backend/app/api/limpeza.py`): para cada texto, a máscara vem das linhas do OCR (`linhas_json`), ou do retângulo do bloco, alargada em proporção à altura das letras. Depois:
  - **Fundo liso** (anel em volta com uma cor só, como o balão branco): preenche com um degradê de 2º grau ajustado ao anel, sem manchas.
  - **Papel limpo com um traço perto** (`so_as_letras`: balão pequeno, que o texto quase enche, ou fala junto da borda do quadro): só as letras são apagadas. Reconstruir a área toda comia a borda do balão.
  - **Fundo com desenho:** LaMa treinado em mangá/anime (`ogkalu/lama-manga-onnx-dynamic`, revisão fixa, Apache 2.0, 200 MB em `data/modelos/`, ONNX na CPU) só num recorte em volta do texto, com máscara mais larga, correção de tom pelo anel e máscara espelhada junto na borda da página (senão o modelo copia letras do espelho).

  O resultado vai para `data/obras/<obra>/capitulos/<cap>/limpas/0001.png`; o original nunca muda. Página sem nada a apagar: `arquivo_limpo = None` e a versão limpa é o original. Imagem: `GET /api/paginas/{id}/imagem?versao=limpa`.

  **O que apagar:** `Bloco.apagar` (None = automático). O automático apaga sempre as marcas d'água / créditos e não apaga o que `parece_desenho()` (confiança < 0,7, letras soltas, números ou símbolos), para não mexer na arte.

  **Texto de outra escrita** (`marcas.de_outra_escrita`): numa obra em inglês feita de mangá japonês sobra japonês desenhado (título da capa, placas, sons). Se mais da metade das letras é japonês/chinês/coreano numa obra em inglês (coreano numa ja/zh, japonês numa ko), o texto é arte: não é apagado nem traduzido (o tradutor devolvia o japonês com um pedaço em português, e saíam quadradinhos na capa). O idioma da obra chega a `sera_apagado`/`precisa_traduzir` dentro do `sites` (`sites_do_capitulo` devolve um `marcas.ContextoDoCapitulo`, que é o mesmo frozenset de nomes de site com `.idioma`).

  **Marcas d'água, endereços de site, créditos e anúncios do grupo** (`backend/app/pipeline/marcas.py`): a usuária quer as páginas sem essa poluição. No automático eles são **apagados** da imagem, **não vão para a tradução** (`precisa_traduzir` em `services/capitulos.py`; economiza tempo e dinheiro) e nada é escrito no lugar. Não contam em `total_blocos`/`blocos_traduzidos`. Detalhes:
  - `e_marca_dagua(texto, sites)`: endereços, frases de crédito/anúncio ("visit our website", "support us", "TL: Fulano", "PROOFREADERS", "WE ARE HIRING"), com tolerância a erros de leitura. As regras evitam falas comuns ("Join us!", "Read it on the way", "RAW MEAT"). Endereço ou convite com letras trocadas pela leitura também conta (`_site_mal_lido`: "E1MANGAORG"; `_convite`: "VISIT OUR WESSITS"). `sites_do_capitulo` aprende o nome dos sites do capítulo ("ezmanga") para pegar pedaços soltos ("NGA EZMANGA", "MANGA");
  - **o grupo de tradução** (`propaganda.aprender_grupo`, guardado em `Obra.grupo_json`): o app aprende na obra inteira o site, o nome do grupo (quem assina "X Translations" em 2+ lugares) e o da equipe (fichas "TS: Fulano QC: Sicrano"). Só valem nomes que não se confundem com uma fala nem com um personagem. Texto que cita um deles é crédito; assinatura ou endereço que a leitura colou num balão sai e a fala fica (`sem_marca`: "RAINBOW D TRANSLATIONS I MUST TAKE…"). Nota do tradutor ("TL/N: suki = gostar") fica: ela explica a história;
  - letra de marca d'água é estilizada: máscara com mais folga (`AreaDeTexto.marca_dagua`);
  - **painel de anúncio inteiro** (`e_anuncio`: "read more chapters", "support us", "follow us", "we are hiring"…): `limpar_pagina(anuncios=…, protegidas=…)` acha a faixa da largura toda entre os espaços lisos da cor de fundo da página (`fundo_da_pagina`) e a pinta com essa cor, se tiver até 2× a largura de altura e nenhum texto da história dentro;
  - `limpeza.REGRA_LIMPEZA` (versão das regras, em `Pagina.regra_limpeza`): ao abrir, `services/manutencao.py` marca para limpar de novo as páginas em que a regra nova muda alguma coisa; o "Processar capítulo" refaz só elas. Antes da 3 (`REGRA_DAS_MARCAS`), são as que têm marca d'água. A 4 (`so_as_letras`) só refaz páginas de mangá (`_limpa_melhor_agora`): nas tiras quase nada muda, e limpar todas levaria mais de uma hora. Regra nova: medir numa cópia do banco quantas páginas ela põe para limpar (quase toda tira tem marca d'água).

  Mexer nos textos de uma página já limpa (mover, criar, apagar, mudar o "apagar") marca `limpeza_desatualizada`. Desempenho: capítulo de 11 tiras de 700×9000 em cerca de 70 s.
- **Colocar a tradução** (letreiramento; `backend/app/pipeline/insercao.py`, tarefa em `backend/app/services/insercao.py`, rotas `POST /api/capitulos/{id}/colocar-traducao` e `POST /api/paginas/{id}/colocar-traducao`): escreve a tradução na imagem limpa, só nos textos que foram apagados (`sera_apagado`) e que não são marca d'água. Para cada texto:
  - **Espaço:** na imagem limpa, a região da cor do fundo ligada à área do original (janela de 2,5× o tamanho do texto; se a região toca a borda da janela, é fundo aberto e cresce pouco). Saem várias caixas candidatas: o retângulo do original crescido para os lados e retângulos centrados de proporções diferentes. Outros textos (e os que ficam no desenho) não são invadidos.
  - **Tamanho e linhas:** a maior letra que cabe sem cortar palavra, até 1,15× a espessura das linhas do original; quebra equilibrada (menor largura com o mesmo número de linhas). Palavra comprida num balão estreito é dividida em sílabas quando a letra cresce bastante com isso (`_entre_silabas`: "pro-va-vel-men-te"). Falas com a mesma letra no original saem com letras parecidas (`_igualar_letras`: a curta cresceria até o limite). A escolha entre candidatas pesa letra grande × formato parecido com o do original (`tamanho * exp(-0,5 * |diferença de proporção|)`), e prefere as que deixam as letras 100% no espaço livre (não encostam em linhas do balão). Texto vertical (ja/zh) não serve de modelo de formato.
  - **Estilo do original** (`backend/app/pipeline/estilo.py`; a usuária quer o resultado parecido com o original sem precisar conferir): a diferença entre a página original e a limpa dá a forma exata das letras. Dela saem a cor (miolo dos traços), o **degradê** (cor no alto × no pé do texto todo — comum em manhwa colorido; só conta se uma das pontas tem cor), o **contorno** (borda com cor que não é só mistura da letra com o fundo; espessura = área da borda ÷ perímetro), o **itálico** (inclinação que mais alinha os traços, linha por linha; ≥ 0,26 com ganho ≥ 1,04) e a **letra grossa** (traço ≥ 0,3 da altura da linha). Calibrado em capítulos reais.
  - **Cor e conferência automática** (`insercao.visual_do_original`): cinza/preto/branco viram preto ou branco puros; cor ou degradê com cor são usados como estão se o contraste com o fundo (ou com o contorno) for ≥ 3; cor fraca é escurecida (ou clareada) só até dar para ler (`_mais_forte`: verde claro vira verde escuro, não preto); senão, estilo seguro: preto no fundo claro, branco no escuro, e sobre desenho contorno da cor oposta. Sem a página original (ou sem diferença medível), também o seguro.
  - **Fontes** (`backend/app/assets/fontes/`, todas SIL OFL com a licença ao lado): Comic Neue Bold (normal), Comic Neue Bold Italic (itálico; a inclinação que falta para chegar à do original — a fonte já inclina 0,20 — é aplicada linha por linha, até +0,3) e Bangers (grossa). Se a fonte do estilo não cabe e a normal cabe, usa a normal. Símbolos que a fonte não tem (♥ ★ ♪) usam uma fonte do sistema (Segoe UI Symbol no Windows) ou são omitidos. Para saber se uma fonte tem a letra, o desenho é comparado com o de `_CARACTERE_QUE_FALTA` (U+10FFFF, que nenhuma fonte tem); não usar caractere de uso privado (U+E000): a Segoe UI Symbol tem desenhos ali, e toda letra que faltava saía como quadradinho. Cada linha é desenhada numa tela transparente e colada na página.
  - **Área do original:** letras dentro da caixa do texto original contam como "no espaço livre" mesmo com linhas de movimento em volta (antes, esses textos saíam minúsculos).
  - **Texto que não muda** (`mesmo_texto`: um nome, "AHH!"): fica a letra do artista, copiada da página original (`_devolver_letras`), sem os pedaços dos textos vizinhos que foram apagados.
  - `manutencao.REGRA_INSERCAO` (versão em `configuracoes.json` → `versoes`): ao subir, as páginas já prontas ficam com a inserção desatualizada e os capítulos entram na fila só para escrever de novo (~20 s por capítulo).

  Resultado em `data/obras/<obra>/capitulos/<cap>/traduzidas/0001.png` (`Pagina.arquivo_traduzido`; None = sem tradução para colocar, a versão traduzida é a limpa). Imagem: `GET /api/paginas/{id}/imagem?versao=traduzida`. Fica `insercao_desatualizada` quando muda a tradução de um texto (à mão ou pela IA), quando a página é limpa de novo ou quando mudam os textos (`marcar_limpeza_desatualizada` marca as duas). Textos que nem no menor tamanho (11 px) cabem viram aviso "ficaram apertados". Desempenho: 11 tiras de 700×9000 em cerca de 18 s.
- **Processar capítulo (botão único)** (`backend/app/services/processamento.py`, rota `POST /api/capitulos/{id}/processar`): a usuária prefere um movimento só. A rota roda ler o texto → traduzir → limpar → colocar a tradução numa única tarefa "encadeada" (`tarefas.atualizar` guarda o fim de cada etapa em `resultados` em vez de concluir). Cada etapa pula o que já está feito, então rodar de novo continua de onde parou. Uma etapa por vez no computador inteiro (`_minha_vez`; cada uma carrega um modelo grande): o capítulo que ela manda processar na hora ou acabou de importar (`processar_na_frente`) passa na frente da fila assim que a etapa atual termina. **A exportação NÃO entra:** a usuária quer dois botões, "Processar capítulo" (todas as etapas até a página pronta) e "Exportar" (separado). Os botões das etapas avulsas continuam existindo.
- **Vários capítulos de uma vez + fila** (`backend/app/pipeline/lote.py`, `backend/app/services/fila.py`, rotas em `backend/app/api/fila.py`): a usuária escolhe uma pasta com uma subpasta (ou um CBZ/ZIP/PDF solto) por capítulo, e tudo é importado e processado sozinho.
  - `numero_do_nome`: número do capítulo pelo nome ("Cap 12", "Chapter 012", "Vol 2 Ch 15" → 15, "[Grupo] Título - 012 [1080p]" → 12), ignorando resolução, ano no fim e volume/temporada. `POST /api/obras/{id}/capitulos/planejar-lote` devolve o plano em ordem crescente; número que a obra já tem (ou repetido no lote) vem `repetido` e é pulado; nome sem número vira o próximo depois do maior.
  - A tela importa cada capítulo pela rota normal (`POST /api/obras/{id}/capitulos` com `numero`), um por vez, e põe cada um na fila assim que entra (`POST /api/fila`).
  - **Fila:** um capítulo por vez (8 GB de RAM), na ordem em que entraram, rodando o "Processar capítulo" com o idioma da obra e o tradutor das Configurações. A ordem fica no banco (`Capitulo.fila_ordem`), então a fila continua quando o app abre de novo (`fila.retomar()` no `lifespan`). Capítulo que falha volta para o fim da fila (até 3 vezes) e não para os outros. O que o próprio app manda refazer entra "sem pressa" (`SEM_PRESSA`): espera tudo o que a usuária pediu. `GET /api/fila` (em processamento + esperando + terminados há pouco, só em memória), `DELETE /api/fila/{capitulo_id}` tira um que espera. Usa `tarefas.criar` + `tarefas.executar` (a mesma tarefa que `iniciar` roda numa thread), então o progresso é o de `GET /api/tarefas/{id}`. A tela pergunta a cada 3 s: a estimativa de quem só espera vale por `VALIDADE_DA_ESTIMATIVA`, e `marcas.e_marca_dagua` guarda a resposta de cada texto (com os 80 capítulos na fila, cada resposta levava 7 s, e a tela de uma obra grande, 3 s).
  - A tela só desiste de pôr na fila com erro 422 (falta chave/idioma); outras falhas tentam de novo no fim. O banco usa `timeout=30` e modo WAL para a fila e a importação gravarem juntas.
- **Páginas que não são da história** (`backend/app/services/propaganda.py`): a usuária quer que saiam do capítulo. São `Pagina.propaganda = True`: sem textos, não lidas, traduzidas, limpas nem mostradas (a API, `biblioteca.paginas_da_historia`, não as manda em `CapituloDetalhe.paginas` nem as conta; só diz quantas saíram, em `paginas_propaganda`). O arquivo original fica guardado. Nunca é tirada página em que ela mexeu, e capítulo ocupado é pulado.
  - **Propaganda repetida:** mesmo arquivo (`Pagina.hash_imagem`, SHA-1) em 3+ capítulos da obra. Numa obra real eram 9 por capítulo, quase metade.
  - **Repetida no capítulo e ícones** (`_repetidas_no_capitulo`, `importacao.e_icone`): pasta salva do navegador vem com cada página duas vezes e com os ícones do site (96×96). Ícone nem é importado.
  - **Página feita só pelo grupo** (`marcas.e_pagina_do_grupo`, no fim da leitura: `tirar_paginas_do_grupo`): créditos, convite para o Discord, piada da equipe. Precisa ter algo que só uma página dessas tem, e metade das letras (ou 5+ textos) do grupo. Tira comprida nunca é: nela o anúncio é um pedaço, que a limpeza apaga.
  - `marcar_propaganda` roda no começo de cada leitura e ao abrir o app.
- **Exportação** (`backend/app/services/exportacao.py`, rotas em `api/exportacao.py`): `GET /api/capitulos/{id}/exportar?formato=cbz|pdf` e `GET /api/obras/{id}/exportar?formato=…&capitulos=…` (vários → um .zip com um arquivo por capítulo numa pasta com o nome da obra, montado aos poucos enquanto baixa; um só → o arquivo dele; sem `capitulos` → a obra inteira). São GET para o navegador baixar direto (não baixar com fetch/blob: os arquivos passam de centenas de MB). Leva só `paginas_da_historia`, na ordem, cada página na versão mais pronta (com a tradução > limpa > original, igual ao leitor). Qualidade: as imagens entram como estão; o CBZ é zip sem compressão + `ComicInfo.xml`; o PDF converte para PNG só o que ele não aceita (WEBP etc.), comprime sem perda (`deflate_images`; sem isso fica ~5× maior) e encolhe a folha de tiras com mais de 14.400 pontos (limite dos leitores de PDF) sem tirar resolução da imagem. Nomes de arquivo sem os caracteres que o Windows recusa. Num capítulo real: CBZ 53 MB em 0,2 s; PDF 61 MB em ~6 s.
- **Ajustes ao abrir o app** (`services/manutencao.ajustes_em_segundo_plano`, numa thread, na ordem; cada um roda uma vez por versão da sua regra, guardada em `configuracoes.json` → `versoes`, e nunca mexe no que a usuária corrigiu à mão):
  1. páginas repetidas (`propaganda.rever_todas_as_obras`, toda vez);
  2. `rever_creditos` (`REGRA_CREDITOS`): aprende o grupo de cada obra, tira as páginas dele e apaga os créditos que passavam por fala. Antes do glossário, porque nome da equipe não é nome da história;
  3. `rever_glossario_automatico` (`REGRA_GLOSSARIO`): tira os termos que o tradutor antigo aprendeu errado e os que não são nomes, e põe os nomes que faltavam;
  4. `rever_textos_lidos` (`REGRA_TEXTOS`: balões encostados viram um bloco por balão, usando o `linhas_json`, sem ler de novo; a fala que ficava no desenho por causa de uma linha mal lida é apagada; texto de outra escrita volta ao desenho; lista pronta de falas curtas e sons; os textos das páginas de mangá ganham a ordem de leitura de hoje), `rever_traducoes_antigas` (`REGRA_PORTUGUES`: regras de português; o que ainda soar de Portugal fica sem tradução para ser refeito) e `rever_insercao_antiga` (`REGRA_INSERCAO`): os capítulos que mudaram entram na fila, também "sem pressa";
  5. `capitulos_a_refazer` (toda vez): os capítulos feitos por um tradutor já trocado, ou com páginas que hoje são lidas melhor (`falta_ler`), entram na fila "sem pressa". Com o Claude escolhido, nenhum entra (custaria dinheiro). As páginas de hoje continuam aparecendo até as novas ficarem prontas;
  6. `fila.retomar()`.

  Nos testes fica desligado (`TRADUTOR_SEM_AJUSTES`), e os testes chamam cada ajuste direto.
- **Um capítulo por vez:** toda tarefa de capítulo começa por `iniciar_tarefa_do_capitulo` (`backend/app/api/comum.py`), que recusa com 409 se outra tarefa já estiver mexendo no mesmo capítulo.
- **Migração do banco:** `migrar()` em `backend/app/core/db.py` adiciona colunas novas a bancos antigos (o SQLite não faz isso sozinho com `create_all`). Coluna nova numa tabela existente → registrar ali.
- **Testes** usam uma pasta de dados temporária (`backend/tests/conftest.py`) e um site falso (`httpx.MockTransport`), sem internet.

## Segredos

- A chave do Claude é colada pela usuária na tela de Configurações do app e fica em `data/configuracoes.json` (pasta `data/` fora do git). A API nunca devolve a chave inteira, só os 4 últimos caracteres. Sem chave salva, o SDK usa a credencial do computador (`ANTHROPIC_API_KEY` ou `ant auth login`). O app só confere se essa credencial existe; nunca lê o arquivo de login.
- Nunca pedir chaves ou códigos pelo chat, nunca gravar chaves em arquivos versionados (`.env` também fica fora do git).

## Regras e convenções

- Idioma das respostas, da interface e da documentação: português do Brasil.
- Tarefas visuais e de interface (telas, cores, layout, componentes) vão para o agente `designer` (`.claude/agents/designer.md`), que segue as referências pessoais em `design/referencias/`.
- Verificar e corrigir português de Portugal (ou qualquer coisa que não soe brasileira) nas traduções vai para o agente `revisor-portugues` (`.claude/agents/revisor-portugues.md`). Ele decide entre regra de troca, sinal no detector ou tradução de novo, prova com testes e varredura nas traduções reais (sempre numa cópia do banco) e não faz commit.
- Nunca alterar a arte original além das áreas de texto; toda edição deve ser não destrutiva (manter as imagens originais intactas).
- Preservar sempre a ordem das páginas em todas as etapas.
<!-- Estilo de código, nomes, padrões de commit, o que evitar. -->
