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
    pipeline/     # importacao, download_url, ocr, traducao (Claude), ia_local, traducao_local, marcas, conferencia,
                  # falas_curtas, correcao_ocr, dicionario, glossario_auto, lote,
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
- **Tempo estimado** (`services/tempo.py`): `CapituloResumo.segundos_estimados` e, na fila, `ItemDaFila.segundos_estimados` + `FilaOut.segundos_total`. Conta o que falta de cada etapa (megapixels das páginas para ler/limpar/colocar; textos para traduzir, ou megapixels × textos por megapixel antes da leitura) × segundos por unidade, mais o tempo fixo de começar cada etapa. O "Processar capítulo" mede cada etapa (`tempo.medir`) e guarda a média (peso 0,3 para a medida nova) em `configuracoes.json` → `tempos`; até a primeira medida valem os números de `REFERENCIA`. Cada tradutor tem a sua medida (`traducao_ia` = gratuito principal, `traducao_local` = reserva, `traducao_claude`), e a vez em que o modelo é baixado não conta.
- **Importação por arquivo** (`backend/app/pipeline/importacao.py`): CBZ/ZIP/PDF/imagens/pasta; ordem natural pelo nome (2 antes de 10). Em PDF, página que é uma imagem inteira é extraída sem perda; o resto é renderizado a 200 dpi.
- **Importação por link** (`backend/app/pipeline/download_url.py`): um link de página HTML (procura as `<img>`, inclusive lazy-load, baixa com `Referer` e descarta logos/anúncios pela largura) ou links diretos de imagens/CBZ/ZIP/PDF. Roda como tarefa em segundo plano (`backend/app/services/tarefas.py`, só em memória), consultada por `GET /api/tarefas/{id}`. Não funciona em sites que montam as páginas só com JavaScript, exigem login ou bloqueiam downloads — nesses casos, orientar a salvar as imagens e importar por arquivo.
- **OCR** (`backend/app/pipeline/ocr.py`): RapidOCR com ONNX na CPU (leve para os 8 GB de RAM da máquina). Detecção PP-OCRv6 para todos os idiomas; leitura PP-OCRv6 para ja/zh/en e PP-OCRv5 coreano para ko. O classificador de rotação fica **desligado** (`use_cls: False`), porque estragava frases curtas. Páginas altas (tiras de manhwa) são lidas em faixas sobrepostas, e as linhas repetidas são removidas. As linhas são agrupadas em **blocos** (balões) e ordenadas: direita→esquerda no japonês, esquerda→direita nos outros. **Balões encostados** (comum no mangá: vizinhos a poucos pixels, ou grudados dividindo a borda) viravam um bloco só, com as linhas misturadas ("You Sus- should picious…") e a tradução atravessando as bordas: `separar_colunas` divide o grupo em colunas lado a lado de 2+ linhas sem largura em comum (num balão o texto é empilhado, então as linhas sempre têm largura em comum); a linha comprida do pé de um balão em diagonal vai para o lado do meio dela; uma linha que o OCR leu atravessando os dois balões ("away such a you wore") é cortada no espaço entre palavras mais perto do vão. Os capítulos já lidos são separados ao abrir o app (ver "Ajustes ao abrir o app"). Só um motor fica carregado por vez, e uma leitura roda por vez (`leitor.trava`). Os modelos são baixados na primeira vez de cada idioma. Leitura de capítulo: tarefa em `backend/app/services/leitura.py`. Rotas de revisão em `backend/app/api/textos.py`. Um teste usa OCR real (balão coreano) e é pulado sem internet/modelos. manga-ocr ficou de reserva, caso o japonês real saia ruim (pesa mais: precisa de torch).
- **Tradução com IA** (`backend/app/pipeline/traducao.py`, tarefa em `backend/app/services/traducao.py`, rotas em `backend/app/api/traducao.py`): Claude Opus 5.5 (`claude-opus-5-5`) pelo SDK `anthropic`, com streaming, `effort: medium`, resposta em JSON por esquema (`output_config.format`) e **fallback do servidor ligado** (`betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`). As instruções e o glossário vão no `system` com cache. O capítulo vai em partes de até 120 textos, na ordem de leitura, cada parte levando as últimas traduções como contexto. A IA devolve a tradução por id de bloco e sugere termos novos, que entram no glossário da obra com `origem="ia"`. Textos vazios e traduções corrigidas à mão (`traducao_editada`) nunca são mandados nem sobrescritos. O custo estimado aparece no fim da tarefa. Erros do SDK viram mensagens amigáveis (`_erro_amigavel`). Testes simulam o Claude; nenhum teste usa a API de verdade.
  - **Português do Brasil também no Claude:** as regras e o detector do tradutor gratuito (`abrasileirar`, `restos_de_portugal`, ver abaixo) valem para os dois tradutores, na hora de traduzir. As instruções (`INSTRUCOES`, texto fixo, então o cache continua) têm uma seção com as armadilhas de Portugal (tu → você, "estar a + infinitivo" → gerúndio, colocação de pronome, vocabulário e expressões) e os casos que dependem do contexto, que o Claude decide ("aborrecido" = chateado ou entediado, "secretária", "adorava" pedindo algo, "magoar"). Depois da resposta, `services/traducao._no_portugues_do_brasil` passa cada tradução por `abrasileirar(texto, do_claude=True)` (termo do glossário que mudaria → fica o texto do Claude); o que `restos_de_portugal` ainda marca volta **uma vez** ao Claude num pedido curto (`montar_pedido_de_revisao`, mesmo `system`, diz o que soou de Portugal), e a resposta só fica se não for marcada (senão fica a versão das regras). O custo do pedido extra entra no custo estimado; se ele falhar, ficam as versões das regras. `do_claude=True` deixa de fora as trocas que estragariam um sentido que também existe no Brasil (`_COM_SENTIDO_NO_BRASIL`: "Ninguém percebeu", "sítio do avô", "ficou puto", "camisola", "esquadra", "isto é"; `_so_gratuito`: "Vossa Majestade", "Você está bem?", "Pois não?", "guardou para si", "hipótese"; ênclise com o/a/me/se: "ajude-a", "Sente-se"). `tests/test_melhorias.py` (`FRASES_DO_BRASIL`, 118 frases, também em CAIXA ALTA) garante que português brasileiro bom não muda nem é marcado: regra nova que quebrar uma delas está errada. `Bloco.motor_traducao` guarda quem traduziu ("claude"/"ia"/"local"; None = de antes, tratado como "local"), e a revisão ao abrir o app (`rever_traducoes_antigas`) usa `do_claude` nas falas do Claude e da I.A. do computador.
- **Tradutor gratuito principal: I.A. de tradução no computador** (`backend/app/pipeline/ia_local.py`, `services/traducao._traduzir_com_ia`): a usuária não quer pagar nada por fora, então este é o tradutor que importa. Hy-MT2 1.8B Q8 (Tencent, Apache 2.0, revisão fixa) no llama.cpp (`llama-server` Vulkan, versão fixa `b13759`), os dois conferidos por SHA-256, 2 GB em `data/modelos/hy-mt2-1.8b/` na primeira vez (download continua de onde parou). Só Windows; nos testes fica desligado (`TRADUTOR_SEM_IA_LOCAL`).
  - **Como foi escolhido** (dez/2026, 105 falas reais dos capítulos 72 e 80 contra um gabarito, nota chrF): NLLB 56,8; TranslateGemma 4B 59,6 (6× mais lento); Hy-MT2 62,7 e 64,8 pelo fluxo do app (o gabarito foi escrito pelo Claude vendo as traduções do NLLB, então pode até favorecê-lo). Também foi melhor lendo 72 falas das obras 1 e 2, que não entraram nos ajustes. Além da nota, ele não pula pedaços da fala, o pior defeito do NLLB. Limites que continuam: gênero de quem fala, palavra de sentido raro ("dash" → "caminhada"). TranslateGemma com a imagem da página, para dizer se fala homem ou mulher, respondeu "mulher" quase sempre (1 de 12 homens certos): não vale a pena.
  - **Contexto:** as falas anteriores vão como conversa (fala → tradução), de 6 a 17, com a janela andando de 12 em 12 (`janela`) para o servidor reaproveitar o começo do pedido. Escrito dentro do pedido, o contexto era traduzido junto (nota 20,8). Sem CAIXA ALTA, com os nomes do glossário preservados, e sem os sons. Só vão as falas mais recentes que cabem em `CONTEXTO` (`que_cabem`): pedido maior é recusado pelo programa.
  - **Programa:** ligado só durante a tarefa, em 127.0.0.1 com porta e senha sorteadas; `--device` obrigatório (senão divide o modelo com a placa integrada) e `-cram 0` (o padrão guarda até 8 GB na memória). Usa ~2,2 GB da placa dedicada; sem placa livre roda no processador (~1,8 s por fala; na GTX 1650, ~0,5 s contando a conferência). Um "job" do Windows o fecha junto com o app. Se cair, religa uma vez; se não der, o NLLB termina o que falta na mesma tarefa (e a etapa final diz quantos textos ele fez). Registro em `data/logs/ia-local.log`.
  - **Mesmos cuidados do NLLB** antes e depois (falas curtas, leitura, gagueira, glossário, nomes aprendidos), mas `abrasileirar(do_claude=True)`, porque o português dele já é do Brasil. Grava `Bloco.motor_traducao = "ia"`.
  - **Conferente automático:** se a tradução sai com alerta, sinal de Portugal ou palavra que não existe (`conferencia.palavras_inventadas`: "AGARRER"), tenta mais duas vezes (uma sorteada, uma sem contexto) e fica com a de melhor nota.
  - **Glossário** (`_GlossarioDaIA`): o que fica igual vai com maiúscula, e aí ela não traduz (9 de 9 falas com "Stalker"; com minúscula, 1 de 9; o jeito oficial, com o termo escrito no pedido, 2 de 9); depois a minúscula volta ("um stalker"). "stalker" fica em inglês em qualquer obra (`_FICAM_EM_INGLES`), a menos que o glossário diga outra coisa. Os termos que o NLLB **traduziu** sozinho (`origem="auto"`: "Inhale" → "inalador", "Stalker" → "perseguidor") não valem para ela, que acerta mais sem eles; continuam no glossário para o NLLB. Ela não aprende termos traduzidos (`_aprender_termos` é só do NLLB); os nomes aprendidos antes valem para os dois.
- **Tradutor gratuito de reserva** (`backend/app/pipeline/traducao_local.py`): entra quando a I.A. acima não consegue rodar. NLLB-200 distilled 1.3B em CTranslate2 int8 (`OpenNMT/nllb-200-distilled-1.3B-ct2-int8`, revisão fixa). Baixa 1,4 GB na primeira vez para `data/modelos/`. Licença CC-BY-NC: uso pessoal. Roda cerca de 0,5 s por balão na CPU; o modelo é carregado só durante a tarefa e liberado no fim. Ele traduz cada texto sozinho, então o app compensa antes e depois:
  - glossário aplicado no texto original;
  - honoríficos comuns protegidos (先輩 → Senpai; 형/오빠/언니/누나/선배 só quando aparecem sozinhos);
  - CAIXA ALTA passada para frase normal e devolvida em maiúsculas;
  - marcas d'água e créditos nem chegam ao tradutor (ver "Marcas d'água" abaixo);
  - `abrasileirar()` troca formas de Portugal pelas do Brasil (tu → você, "estou a fazer" → "estou fazendo", ênclise → próclise, vocabulário). Só ficam palavras sem outro sentido: "metas", "falas" e "chamas" ficam de fora por serem substantivos. Formas de "tu" por regra, conferidas no dicionário (só troca se a forma antiga é rara e a nova é bem mais comum: "existe", "triste", "casas" nunca mudam): pretérito ("passaste" → "passou", "te tornaste" → "se tornou"), subjuntivo depois de "não"/"que" ("não penses" → "não pense"), infinitivo ("de me quereres" → "de me querer"), imperativo no começo da frase só de uma lista fechada ("Te acalma" → "Se acalme"; "Te ama" fica). Expressões: "pára" → "pare", "sê" → "seja", ", está bem?" → ", certo?", "porque" em pergunta → "por que", "O meu…" no começo → "Meu…", acentos ("incómodo" → "incômodo"). Gagueira ("A-A LUCE?") não é ênclise. Palavra cuja troca muda o gênero (`_COM_GENERO`: "casa de banho" → "banheiro", "ecrã" → "tela") leva o artigo junto ("à casa de banho" → "ao banheiro"), e o artigo errado já guardado é consertado ("A BANHEIRO" → "O BANHEIRO"). Pronome antes do auxiliar vai para depois dele ("não me vai beijar" → "não vai me beijar", "te ter deixado" → "ter te deixado"); isso roda depois das trocas de "tu" (para pegar "não me podes perdoar" → "não pode me perdoar") e a maiúscula do começo passa para o auxiliar ("Me tenho perguntado" → "Tenho me perguntado"). Versão 6 (`REGRA_PORTUGUES = 6`): expressões ("Bem-vindo a casa" → "de volta", "Tem cuidado" → "Tome cuidado", "deitou fora", "tenho fome" → "estou com fome", "isso é mau", "o tipo ali" → "cara"), "apanhar" com objeto → "pegar" (sozinho, "apanhou do pai", fica), acento antes de m/n só quando o dicionário confirma a forma do Brasil ("gémeo" → "gêmeo"; "Pokémon" fica), e "a + infinitivo" só vira gerúndio se o gerúndio existe ("está a par", "a favor", "a partir de amanhã" ficam).
  - **sobra de Portugal** (`restos_de_portugal`): a usuária não confere as traduções (seria spoiler), então o app precisa garantir sozinho o português do Brasil. Depois das trocas, o detector procura o que ainda soa de Portugal: palavra da lista, ênclise com te/lhe/vos, mesóclise, "estar a + infinitivo", expressões ("lamento imenso", "é suposto", "até ao", "-ámos", "o que se passa", "demasiado", "à espera"…), pretérito com "tu" raro ("acalmaste"), "a + infinitivo" no lugar do gerúndio quando nenhum verbo antes pede o "a" ("os sentimentos a desaparecer", mas não "voltou a sair" nem "trabalho a fazer"; só marca, porque "cartas a enviar" também é do Brasil) e verbo com "tu" que nenhuma troca pegou (forma rara cuja forma sem o "s" é bem mais comum, no começo da frase ou depois de "não/já/se/me/te…": "Treinas sempre…?"). Na escolha entre as 4 opções, cada sinal tira `PESO_PORTUGAL` (0,6) da nota, então ganha a mais brasileira. Nas traduções já feitas, o que ainda for marcado depois das regras é apagado e traduzido de novo (ver "Ajustes ao abrir o app"). Ao achar uma forma nova de Portugal: regra em `abrasileirar` + sinal no detector + teste + subir `REGRA_PORTUGUES`. As regras e o detector valem também para as traduções do Claude (ver "Tradução com IA"); conferir `FRASES_DO_BRASIL` e, se a forma tiver outro sentido no Brasil, deixá-la fora do modo `do_claude`.
  - **frase inventada** (`conferencia.sem_o_inventado`): com alerta `a_mais` e mais frases que o original, fica só o mesmo número de frases ("ARE YOU ALRIGHT?" → "ESTÁ BEM? - SIM." vira "ESTÁ BEM?").
  - **parênteses e ponto inventados** (`conferencia.sem_parenteses_inventados`, `sem_ponto_inventado`): "Dash" → "Dash (Dash)" vira "Dash" se o original não tem parênteses; ponto final some se o original não termina com pontuação ("SMA" → "SMA.").

  Consertos extras (todos no serviço `_traduzir_lote_local`, na ordem):
  - **falas curtas** (`pipeline/falas_curtas.py`): "Hey.", "B-but...", "Really?!" usam uma lista pronta (en/ja/ko), porque o modelo inventa nelas; sons e interjeições ficam iguais ("Ahaha", "Hehe"); **onomatopeias e ações desenhadas** (`_SONS_EN`: "CLICK" → "CLIC", "Ding dong" → "Ding-dong", "Yawn" → "Bocejo", "Dash" → "Corre", "beep CLICK" → "bip CLIC"; o modelo dava "CLIQUE NELES.", "O quê?", "Bocejar.") têm a sua lista, com repetição e a caixa de cada palavra; gagueira, reticências iniciais e pontuação são mantidas. Não vale se o glossário mexe no texto;
  - **erros de leitura** (`pipeline/correcao_ocr.py`, só inglês, com o dicionário `wordfreq` em `pipeline/dicionario.py`): palavra cortada no fim da linha ("neighbor- hood", "MAYUMI- CHAN" → "MAYUMI-CHAN"; gagueira "TO- TODAY" fica), palavras grudadas ("ANDI" → "AND I"), acento que o inglês não tem ("RÉAPER"), letras trocadas ("ENOLIGH" → "ENOUGH"). Só mexe em palavra rara quando o conserto dá palavras comuns, e nunca nas palavras do glossário (`_corrigir`: "Haewon" virava "HAE WON" em 88 falas); o texto guardado não muda;
  - a gagueira sai antes de traduzir e volta depois ("B-BUT I" → "M-MAS EU");
  - **escolha entre opções** (`traduzir_e_conferir`): o modelo gera 4 opções; cada uma ganha nota (a do modelo, menos coisa inventada, travessão inventado, nome trocado); as quase empatadas (até 0,05) são traduzidas de volta e ganha a que volta mais parecida com o original ("O perdedor" × "O vencedor"). Palavra que ficou em inglês **não** tira nota (o modelo a trocava por outra errada: "Reaper" → "Ceia"); vira só alerta.

  - **pedaço pulado** ("HEY, DID YOU HEAR?!" → "OUVIU?"): a fala é traduzida por partes (frases, ou chamada + resto) e o resultado fica se o alerta `a_menos` some.

  **Glossário que aprende sozinho** (`pipeline/glossario_auto.py`, só obras em inglês, no tradutor gratuito): a usuária quer tudo automático, sem conferir à mão.
  - antes de traduzir: nomes que aparecem em 2+ textos confiáveis, com frequência parecida em inglês e português (ou desconhecidos e repetidos 3+ vezes), entram como "fica igual" (`origem="auto"`);
  - depois de traduzir: cada palavra que ficou em inglês (alerta `ingles`) vira candidatas de expressão em volta (`frases_candidatas`: até 3 palavras presentes em todas as ocorrências, da maior para a menor, sem palavras funcionais em lugar nenhum: "kind of timing" não é termo). `TradutorLocal.traduzir_termos` traduz cada uma em frases-modelo ("the X") e só aceita opção sem inglês cuja volta lembra o termo (semelhança ≥ 0,6): "reaper" → "Requeijão" é recusado, "Grim Reaper" → "Ceifador" é aceito. Os termos aceitos entram no glossário (`origem="auto"`) e todos os textos do capítulo com eles são traduzidos de novo na mesma tarefa. Até 15 expressões tentadas por capítulo (~2 s cada).
  - **provas para virar termo traduzido** (`termo_aceitavel`, `traducao_aceitavel`): o gratuito deixa em inglês sobretudo nomes, siglas, erros de leitura, marcas e sons, e traduzir esses sozinho dava termos errados para a obra toda ("Moving" → "Movendo" fazia "I'm moving" virar "sou Movendo"; "Click" → "Clique em"; "Yabai Soggy Loaf" → "Pão de Açúcar Yabai"). Só entra termo com toda palavra de frequência entre 2,0 e 4,0 no inglês (`FREQUENCIA_MINIMA/MAXIMA_DE_TERMO`), sem som, que apareça dentro de frases (som desenhado aparece sozinho); e a tradução não pode ter pedaço sem traduzir ("Gémeo Fwin"), pronome no começo ("Se esgueirar"), preposição no fim ("Clique em"), gerúndio ("Movendo") nem sinal de Portugal. Termos que ficam iguais (nomes, sons como "Hehe") continuam: protegem a palavra dentro das frases. `termo_automatico_ruim` aplica as mesmas regras aos termos já guardados (ver "Ajustes ao abrir o app").
  - termos da usuária (`origem="usuaria"`) nunca são trocados; editar um termo automático o torna da usuária. `GET /api/glossarios` lista os glossários de todas as obras (página "Glossários").

  O tradutor padrão fica salvo em `data/configuracoes.json` (`motor_traducao`). Sem escolha salva, vale o Claude se houver chave, senão o gratuito. `POST /traduzir` aceita `motor` para uma vez só.
- **Conferência das traduções** (`backend/app/pipeline/conferencia.py`): toda tradução (Claude ou gratuita) grava em `Bloco.alertas_json` os sinais de que vale conferir: `ingles` (palavra ficou em inglês, decidido comparando a frequência em inglês e em português; nomes, "Lady"/"Sir" e palavras do glossário não contam; traz `palavras` para o atalho do glossário), `sobra` (pedaço em japonês/coreano sem traduzir), `a_mais` (inventou), `a_menos` (pulou um pedaço) e `sentido` (só gratuito, só inglês, só frases de 4+ palavras: a tradução de volta ficou diferente do original). `BlocoOut.alertas` mostra os alertas só se o texto tem tradução, não foi conferido (`Bloco.conferido`) e será apagado; `CapituloResumo.textos_para_conferir` conta. **A interface não tem mais conferência manual** (a usuária não vai usar: a tela de revisão de textos e os avisos "Conferir" saíram); os alertas continuam servindo às decisões automáticas, e as rotas de textos do backend continuam existindo. Tradução nova que muda o texto zera `conferido`; corrigir à mão zera os alertas. `POST /traduzir` aceita `blocos` para traduzir de novo só alguns textos (usado depois de ensinar um termo no glossário).
- **Limpeza** (`backend/app/pipeline/limpeza.py`, tarefa em `backend/app/services/limpeza.py`, rotas em `backend/app/api/limpeza.py`): para cada texto, a máscara vem das linhas do OCR (`linhas_json`), ou do retângulo do bloco, alargada em proporção à altura das letras. Depois:
  - **Fundo liso** (anel em volta com uma cor só, como o balão branco): preenche com um degradê de 2º grau ajustado ao anel, sem manchas.
  - **Fundo com desenho:** LaMa treinado em mangá/anime (`ogkalu/lama-manga-onnx-dynamic`, revisão fixa, Apache 2.0, 200 MB em `data/modelos/`, ONNX na CPU) só num recorte em volta do texto, com máscara mais larga, correção de tom pelo anel e máscara espelhada junto na borda da página (senão o modelo copia letras do espelho).

  O resultado vai para `data/obras/<obra>/capitulos/<cap>/limpas/0001.png`; o original nunca muda. Página sem nada a apagar: `arquivo_limpo = None` e a versão limpa é o original. Imagem: `GET /api/paginas/{id}/imagem?versao=limpa`.

  **O que apagar:** `Bloco.apagar` (None = automático). O automático apaga sempre as marcas d'água / créditos e não apaga o que `parece_desenho()` (confiança < 0,7, letras soltas, números ou símbolos), para não mexer na arte.

  **Texto de outra escrita** (`marcas.de_outra_escrita`): numa obra em inglês feita de mangá japonês sobra japonês desenhado (título da capa, placas, sons). Se mais da metade das letras é japonês/chinês/coreano numa obra em inglês (coreano numa ja/zh, japonês numa ko), o texto é arte: não é apagado nem traduzido (o tradutor devolvia o japonês com um pedaço em português, e saíam quadradinhos na capa). O idioma da obra chega a `sera_apagado`/`precisa_traduzir` dentro do `sites` (`sites_do_capitulo` devolve um `marcas.ContextoDoCapitulo`, que é o mesmo frozenset de nomes de site com `.idioma`).

  **Marcas d'água, endereços de site, créditos e anúncios do grupo** (`backend/app/pipeline/marcas.py`): a usuária quer as páginas sem essa poluição. No automático eles são **apagados** da imagem, **não vão para a tradução** (`precisa_traduzir` em `services/capitulos.py`; economiza tempo e dinheiro) e nada é escrito no lugar. Não contam em `total_blocos`/`blocos_traduzidos`. Detalhes:
  - `e_marca_dagua(texto, sites)`: endereços, frases de crédito/anúncio ("visit our website", "support us", "TL: Fulano", "PROOFREADERS", "WE ARE HIRING"), com tolerância a erros de leitura. As regras evitam falas comuns ("Join us!", "Read it on the way", "RAW MEAT"). `sites_do_capitulo` aprende o nome dos sites do capítulo ("ezmanga") para pegar pedaços soltos ("NGA EZMANGA", "MANGA");
  - letra de marca d'água é estilizada: máscara com mais folga (`AreaDeTexto.marca_dagua`);
  - **painel de anúncio inteiro** (`e_anuncio`: "read more chapters", "support us", "follow us", "we are hiring"…): `limpar_pagina(anuncios=…, protegidas=…)` acha a faixa da largura toda entre os espaços lisos da cor de fundo da página (`fundo_da_pagina`) e a pinta com essa cor, se tiver até 2× a largura de altura e nenhum texto da história dentro;
  - `limpeza.REGRA_LIMPEZA` (versão das regras, em `Pagina.regra_limpeza`): ao abrir, `services/manutencao.py` marca para limpar de novo as páginas limpas com regra antiga que têm marca d'água; o "Processar capítulo" refaz só elas.

  Mexer nos textos de uma página já limpa (mover, criar, apagar, mudar o "apagar") marca `limpeza_desatualizada`. Desempenho: capítulo de 11 tiras de 700×9000 em cerca de 70 s.
- **Colocar a tradução** (letreiramento; `backend/app/pipeline/insercao.py`, tarefa em `backend/app/services/insercao.py`, rotas `POST /api/capitulos/{id}/colocar-traducao` e `POST /api/paginas/{id}/colocar-traducao`): escreve a tradução na imagem limpa, só nos textos que foram apagados (`sera_apagado`) e que não são marca d'água. Para cada texto:
  - **Espaço:** na imagem limpa, a região da cor do fundo ligada à área do original (janela de 2,5× o tamanho do texto; se a região toca a borda da janela, é fundo aberto e cresce pouco). Saem várias caixas candidatas: o retângulo do original crescido para os lados e retângulos centrados de proporções diferentes. Outros textos (e os que ficam no desenho) não são invadidos.
  - **Tamanho e linhas:** a maior letra que cabe sem cortar palavra, até 1,15× a espessura das linhas do original; quebra equilibrada (menor largura com o mesmo número de linhas). A escolha entre candidatas pesa letra grande × formato parecido com o do original (`tamanho * exp(-0,5 * |diferença de proporção|)`), e prefere as que deixam as letras 100% no espaço livre (não encostam em linhas do balão). Texto vertical (ja/zh) não serve de modelo de formato.
  - **Estilo do original** (`backend/app/pipeline/estilo.py`; a usuária quer o resultado parecido com o original sem precisar conferir): a diferença entre a página original e a limpa dá a forma exata das letras. Dela saem a cor (miolo dos traços), o **degradê** (cor no alto × no pé do texto todo — comum em manhwa colorido; só conta se uma das pontas tem cor), o **contorno** (borda com cor que não é só mistura da letra com o fundo; espessura = área da borda ÷ perímetro), o **itálico** (inclinação que mais alinha os traços, linha por linha; ≥ 0,26 com ganho ≥ 1,04) e a **letra grossa** (traço ≥ 0,3 da altura da linha). Calibrado em capítulos reais.
  - **Cor e conferência automática** (`insercao.visual_do_original`): cinza/preto/branco viram preto ou branco puros; cor ou degradê com cor são usados como estão se o contraste com o fundo (ou com o contorno) for ≥ 3; senão, estilo seguro: preto no fundo claro, branco no escuro, e sobre desenho contorno da cor oposta. Sem a página original (ou sem diferença medível), também o seguro.
  - **Fontes** (`backend/app/assets/fontes/`, todas SIL OFL com a licença ao lado): Comic Neue Bold (normal), Comic Neue Bold Italic (itálico; a inclinação que falta para chegar à do original — a fonte já inclina 0,20 — é aplicada linha por linha, até +0,3) e Bangers (grossa). Se a fonte do estilo não cabe e a normal cabe, usa a normal. Símbolos que a fonte não tem (♥ ★ ♪) usam uma fonte do sistema (Segoe UI Symbol no Windows) ou são omitidos. Para saber se uma fonte tem a letra, o desenho é comparado com o de `_CARACTERE_QUE_FALTA` (U+10FFFF, que nenhuma fonte tem); não usar caractere de uso privado (U+E000): a Segoe UI Symbol tem desenhos ali, e toda letra que faltava saía como quadradinho. Cada linha é desenhada numa tela transparente e colada na página.
  - **Área do original:** letras dentro da caixa do texto original contam como "no espaço livre" mesmo com linhas de movimento em volta (antes, esses textos saíam minúsculos).
  - `manutencao.REGRA_INSERCAO` (versão em `configuracoes.json` → `versoes`): ao subir, as páginas já prontas ficam com a inserção desatualizada e os capítulos entram na fila só para escrever de novo (~20 s por capítulo).

  Resultado em `data/obras/<obra>/capitulos/<cap>/traduzidas/0001.png` (`Pagina.arquivo_traduzido`; None = sem tradução para colocar, a versão traduzida é a limpa). Imagem: `GET /api/paginas/{id}/imagem?versao=traduzida`. Fica `insercao_desatualizada` quando muda a tradução de um texto (à mão ou pela IA), quando a página é limpa de novo ou quando mudam os textos (`marcar_limpeza_desatualizada` marca as duas). Textos que nem no menor tamanho (11 px) cabem viram aviso "ficaram apertados". Desempenho: 11 tiras de 700×9000 em cerca de 18 s.
- **Processar capítulo (botão único)** (`backend/app/services/processamento.py`, rota `POST /api/capitulos/{id}/processar`): a usuária prefere um movimento só. A rota roda ler o texto → traduzir → limpar → colocar a tradução numa única tarefa "encadeada" (`tarefas.atualizar` guarda o fim de cada etapa em `resultados` em vez de concluir). Cada etapa pula o que já está feito, então rodar de novo continua de onde parou. **A exportação NÃO entra:** a usuária quer dois botões, "Processar capítulo" (todas as etapas até a página pronta) e "Exportar" (separado). Os botões das etapas avulsas continuam existindo.
- **Vários capítulos de uma vez + fila** (`backend/app/pipeline/lote.py`, `backend/app/services/fila.py`, rotas em `backend/app/api/fila.py`): a usuária escolhe uma pasta com uma subpasta (ou um CBZ/ZIP/PDF solto) por capítulo, e tudo é importado e processado sozinho.
  - `numero_do_nome`: número do capítulo pelo nome ("Cap 12", "Chapter 012", "Vol 2 Ch 15" → 15, "[Grupo] Título - 012 [1080p]" → 12), ignorando resolução, ano no fim e volume/temporada. `POST /api/obras/{id}/capitulos/planejar-lote` devolve o plano em ordem crescente; número que a obra já tem (ou repetido no lote) vem `repetido` e é pulado; nome sem número vira o próximo depois do maior.
  - A tela importa cada capítulo pela rota normal (`POST /api/obras/{id}/capitulos` com `numero`), um por vez, e põe cada um na fila assim que entra (`POST /api/fila`).
  - **Fila:** um capítulo por vez (8 GB de RAM), na ordem em que entraram, rodando o "Processar capítulo" com o idioma da obra e o tradutor das Configurações. A ordem fica no banco (`Capitulo.fila_ordem`), então a fila continua quando o app abre de novo (`fila.retomar()` no `lifespan`). Erro num capítulo não para a fila. `GET /api/fila` (em processamento + esperando + terminados há pouco, só em memória), `DELETE /api/fila/{capitulo_id}` tira um que espera. Usa `tarefas.criar` + `tarefas.executar` (a mesma tarefa que `iniciar` roda numa thread), então o progresso é o de `GET /api/tarefas/{id}`.
  - A tela só desiste de pôr na fila com erro 422 (falta chave/idioma); outras falhas tentam de novo no fim. O banco usa `timeout=30` e modo WAL para a fila e a importação gravarem juntas.
- **Páginas de propaganda repetidas** (`backend/app/services/propaganda.py`): página com o mesmo arquivo (`Pagina.hash_imagem`, SHA-1) em 3+ capítulos da obra é propaganda (capas de outras obras, créditos do grupo). Numa obra real eram 9 por capítulo, quase metade das páginas. Ela vira `Pagina.propaganda = True`: sem textos, não é lida, traduzida, limpa nem recebe tradução (conta como pronta; a imagem é o original). `marcar_propaganda` roda no começo de cada leitura de capítulo e ao abrir o app, e vale também para capítulos já processados (apaga os textos e as versões limpa/traduzida; pula capítulos ocupados e páginas em que a usuária mexeu). A usuária quer essas páginas **tiradas do capítulo**, como os créditos escritos nas páginas: a API (`biblioteca.paginas_da_historia`) não as manda em `CapituloDetalhe.paginas` nem as conta no resumo (total, progresso, capa); só manda quantas foram tiradas (`paginas_propaganda`). Os arquivos originais continuam guardados. A exportação (CBZ/PDF) também deve usar só `paginas_da_historia`.
- **Exportação** (`backend/app/services/exportacao.py`, rotas em `api/exportacao.py`): `GET /api/capitulos/{id}/exportar?formato=cbz|pdf` e `GET /api/obras/{id}/exportar?formato=…&capitulos=…` (vários → um .zip com um arquivo por capítulo numa pasta com o nome da obra, montado aos poucos enquanto baixa; um só → o arquivo dele; sem `capitulos` → a obra inteira). São GET para o navegador baixar direto (não baixar com fetch/blob: os arquivos passam de centenas de MB). Leva só `paginas_da_historia`, na ordem, cada página na versão mais pronta (com a tradução > limpa > original, igual ao leitor). Qualidade: as imagens entram como estão; o CBZ é zip sem compressão + `ComicInfo.xml`; o PDF converte para PNG só o que ele não aceita (WEBP etc.), comprime sem perda (`deflate_images`; sem isso fica ~5× maior) e encolhe a folha de tiras com mais de 14.400 pontos (limite dos leitores de PDF) sem tirar resolução da imagem. Nomes de arquivo sem os caracteres que o Windows recusa. Num capítulo real: CBZ 53 MB em 0,2 s; PDF 61 MB em ~6 s.
- **Ajustes ao abrir o app** (`services/manutencao.ajustes_em_segundo_plano`, numa thread): propaganda repetida → `tirar_termos_automaticos_ruins` (termos aprendidos sozinhos que as regras de hoje recusam saem; os textos com eles, não editados, ficam sem tradução para a fila traduzir de novo; roda toda vez) → `rever_textos_lidos` (uma vez por `REGRA_TEXTOS`, em textos que a usuária não mexeu: balões encostados viram um bloco por balão usando o `linhas_json`, sem ler de novo, e os blocos novos ficam sem tradução; texto de outra escrita perde a tradução e, se a regra antiga o apagava, a página é limpa de novo; nas traduções do gratuito, fala curta/som recebe a tradução da lista e saem os parênteses inventados; nas páginas que vão ser escritas de novo sai também o ponto inventado) → `rever_traducoes_antigas` (regras novas de português e corte do inventado nas traduções não editadas, uma vez por `REGRA_PORTUGUES`, versão guardada em `configuracoes.json` → `versoes`; texto que `restos_de_portugal` ainda marca fica sem tradução e o capítulo entra na fila para traduzir de novo); os capítulos que mudaram entram na fila só para colocar a tradução de novo → `fila.retomar()`. Nos testes fica desligado (`TRADUTOR_SEM_AJUSTES`), e os testes chamam cada ajuste direto.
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
