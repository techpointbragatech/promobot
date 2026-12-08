# PromoBot 🤖🛒

Um robô que vigia os preços dos supermercados portugueses e mostra a toda a gente as **promoções verdadeiras**, num site que se pode instalar no telemóvel como uma app.

## O que faz

- **Percorre as lojas sozinho**, várias vezes por dia, e respeita o `robots.txt` de cada loja:

  | Loja | O que o robô lê |
  |---|---|
  | Pingo Doce | 1.ª página de cada categoria (~480 categorias) + páginas de promoções |
  | Auchan | Categorias completas, com paginação |
  | Lidl | Campanhas semanais (Promoções da semana, Ofertas Lidl Plus, etc.) |
  | Aldi | Oportunidades da semana |
  | Radio Popular | Eletrodomésticos e tecnologia (secção /tecnologia): 1.ª página de cada categoria |
  | Continente | 1.ª página de cada (sub)categoria (o robots.txt proíbe a paginação) |

  Intermarché e El Corte Inglés bloqueiam robôs (HTTP 403) e a Mercadona e o Minipreço não respondem, por isso não estão incluídos.
- **Guarda o histórico de preços** de cada produto.
- **Deteta promoções**:
  - quando a loja mostra um preço riscado com desconto ≥ 10%;
  - quando o preço está ≥ 8% abaixo da média dos últimos 30 dias.
- **Desmascara descontos falsos**: se a loja diz «antes 5€» e o robô nunca viu o produto a 5€ no último mês, a promoção aparece marcada com ⚠️.
- **Qualquer pessoa pode seguir um produto** de outra loja: basta colar o link.
- **Site público**, rápido no telemóvel e instalável como app (PWA), com:
  - filtros por categoria e por loja;
  - pesquisa sem acentos;
  - gráfico do histórico de cada produto.
- **Canal de Telegram (opcional)**: publica automaticamente as melhores promoções.
- **Compara o mesmo produto entre lojas**, com o preço por kg / litro / unidade, na página de cada produto.
- **Lista de compras** (`/lista`): escreves o que precisas e vês em que supermercado fica mais barato.
- **Top 20 de hoje** (`/melhores`): as maiores promoções verdadeiras, sem procurar.
- **Ajustes** (`/ajustes`): «as minhas lojas» (esconde as outras), letra maior e avisos quando um favorito
  entra em promoção (notificação do telemóvel; no Android com a app instalada, mesmo com a app fechada).
- **API JSON**: `/api/promocoes`, `/api/produto/{id}` e `/api/estado`.

## Experimentar no teu computador

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
MAX_LISTING_PAGES_PER_STORE=15 uvicorn app.main:app --reload
```

Abre http://localhost:8000. A primeira volta do robô começa logo ao arrancar.

Testes: `pytest -q`

## Online grátis com o GitHub (como está publicado)

O PromoBot está publicado em **https://promobot.store** sem servidor e sem custos:

- O **GitHub Actions** corre o robô de 6 em 6 horas (`.github/workflows/robo.yml`): vai às lojas, atualiza os preços
  e gera o site como ficheiros (`python -m app.static_build --crawl --out _site`).
- O **GitHub Pages** publica esses ficheiros em `promobot.store`.
- O histórico de preços fica no ramo **`dados`** (`promobot.db.gz`), substituído a cada volta, por isso não cresce.
- Pesquisa, filtros, favoritos e carrinho funcionam no browser de cada pessoa, a partir de `/dados/produtos.json`.
- Para correr o robô já: separador **Actions** → «Robô PromoBot» → **Run workflow**.
- Para pôr um destaque patrocinado: edita `patrocinios.json` (ver `patrocinios.exemplo.json`) e faz commit.

No site estático não há «Seguir um produto», nem formulário de pedidos (passa a email), nem contagem de visualizações
dos destaques — essas partes precisam do servidor descrito abaixo.

**DNS na Dominios.pt** (para `promobot.store`): registos **A** de `@` para `185.199.108.153`, `185.199.109.153`,
`185.199.110.153` e `185.199.111.153`, e um **CNAME** de `www` para `techpointbragatech.github.io`.

## Pôr online, sempre a trabalhar (alternativa com servidor)

O mais simples e barato é um **servidor VPS pequeno**, por exemplo Hetzner CX22 (~4 €/mês) ou outro equivalente:

1. Cria o servidor com Ubuntu e instala o Docker: `curl -fsSL https://get.docker.com | sh`.
2. Copia esta pasta para o servidor e cria o `.env`: `cp .env.example .env`.
3. No sítio onde compraste o domínio **promobot.store**, cria dois registos DNS do tipo **A**, ambos com o IP do servidor:
   `@` (promobot.store) e `www` (www.promobot.store). O `Caddyfile` já está preparado para este domínio.
4. Arranca tudo: `docker compose up -d --build`.

O robô corre 24/7, reinicia sozinho se o servidor reiniciar, e o Caddy trata do HTTPS. Os dados ficam em `./data/promobot.db`.

**Alternativa sem servidor próprio**: Railway, Render ou Fly.io também correm o `Dockerfile` diretamente. Liga um *volume* persistente montado em `/data`, senão o histórico perde-se a cada deploy.

## Canal de Telegram

1. Fala com o @BotFather no Telegram e cria um bot (`/newbot`). Guarda o token.
2. Cria um canal público e adiciona o bot como administrador.
3. No `.env`, preenche `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID=@nome_do_canal`.

## Adicionar mais lojas

Cria um ficheiro em `app/parsers/` com o mesmo formato de `auchan.py` e regista-o em `app/stores.py`. Tem de ter:

- `SEEDS`: as páginas de categoria por onde o robô começa;
- `listing_urls()`: como se pagina uma categoria;
- `parse_listing()`: como se lê cada produto da grelha.

Lojas que podiam ser as próximas: Worten, Fnac, Radio Popular. Antes de escrever o leitor, confirma que a loja não bloqueia robôs e lê o `robots.txt`.

## Regras de boa conduta

- O robô só lê páginas públicas permitidas pelo `robots.txt` (no Continente, por exemplo, isso exclui a pesquisa e a paginação).
- Faz uma pausa de 2 s entre pedidos à mesma loja e abranda se a loja pedir.
- Antes de lançar publicamente, lê os termos de utilização de cada loja.

## Ganhar dinheiro: donativos e patrocínios

**Donativos (`/apoiar`).** Cria uma conta no Ko-fi ou Buy Me a Coffee e põe o link em `SUPPORT_URL` no `.env`.
Opcionalmente, `SUPPORT_MBWAY` com um número MB WAY (fica público). Sem nada preenchido, a página mostra só formas grátis de ajudar.

**Destaques patrocinados (`/anunciar`).** Os destaques vivem em `data/patrocinios.json` (copia `patrocinios.exemplo.json`).
O ficheiro é relido sozinho, não é preciso reiniciar. Cada destaque tem:

| Campo | O que é |
|---|---|
| `id` | identificador curto, minúsculas e hífenes (`talho-ze`) |
| `nome`, `texto` | o que aparece no cartão (texto até 140 caracteres) |
| `link` | site/Instagram do anunciante (tem de ser `https://`) |
| `imagem` | opcional: `https://...` ou `/static/...` |
| `loja` | opcional: `lidl`, `pingodoce`, … para aparecer só nesse separador; vazio = página inicial |
| `inicio`, `fim` | datas `AAAA-MM-DD` (o destaque liga e desliga sozinho) |
| `ativo` | `false` para pausar |

Aparecem no máximo 3 de cada vez, em ordem rodada, sempre com a etiqueta **Patrocinado**.
Para ver quantas vezes cada um foi visto e clicado, abre `/admin/patrocinios` e escreve o `ADMIN_TOKEN`.
Só contamos totais por dia — nada sobre quem viu ou clicou, por isso não é preciso aviso de cookies.

> Antes de cobrar, confirma com um contabilista como faturar (atividade aberta, IVA).

## Termos, privacidade e responsável

O site já inclui:

- **Termos de utilização** (`/termos`);
- **Privacidade e cookies** (`/privacidade`);
- **Descarregar a app** (`/instalar`);
- rodapé com links para as páginas legais e o email de contacto.

O site é mantido pelo **PromoBot**, que é o responsável pelos dados. Isto configura-se no `.env`:

```
OWNER_NAME=PromoBot          # responsável pelo site
OWNER_URL=                   # página de contactos do responsável (opcional)
OWNER_NIF=
OWNER_ADDRESS=
CONTACT_EMAIL=promobot011@gmail.com   # email do PromoBot
```

O RGPD exige uma forma de contacto para pedidos de privacidade. Se não houver email, convém indicar em `OWNER_URL` uma página com contactos.

Os textos legais são um ponto de partida bem fundamentado, mas não substituem aconselhamento jurídico: convém pedir a um advogado que os reveja antes do lançamento.
