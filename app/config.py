"""Configuração por variáveis de ambiente (ver .env.example)."""
import os


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


DATABASE_PATH = os.environ.get("DATABASE_PATH", "data/promobot.db")

# Robô
CRAWL_INTERVAL_MINUTES = _int("CRAWL_INTERVAL_MINUTES", 360)  # ciclo completo a cada 6h
REQUEST_DELAY_SECONDS = _float("REQUEST_DELAY_SECONDS", 2.0)  # pausa entre pedidos à mesma loja
MAX_LISTING_PAGES_PER_STORE = _int("MAX_LISTING_PAGES_PER_STORE", 400)
CRAWL_ON_STARTUP = os.environ.get("CRAWL_ON_STARTUP", "1") == "1"
ENABLED_STORES = [s.strip() for s in os.environ.get("ENABLED_STORES", "continente,pingodoce,auchan,lidl,aldi").split(",") if s.strip()]
USER_AGENT = os.environ.get(
    "USER_AGENT",
    "Mozilla/5.0 (compatible; PromoBot/1.0; +https://promobot.store/sobre) Chrome/130 Safari/537.36",
)

# Deteção de promoções
MIN_DISCOUNT_PCT = _float("MIN_DISCOUNT_PCT", 10.0)  # desconto mínimo para contar como promoção
HISTORY_DROP_PCT = _float("HISTORY_DROP_PCT", 8.0)  # descida face à mediana de 30 dias

# Site público
SITE_NAME = os.environ.get("SITE_NAME", "PromoBot")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")  # protege /admin/crawl
MAX_USER_PRODUCTS = _int("MAX_USER_PRODUCTS", 2000)

# Telegram (opcional): canal público onde o robô publica as melhores promoções
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")  # ex.: @promobot_pt
# link público do canal, mostrado no site (por omissão, a partir do @nome do canal)
TELEGRAM_URL = os.environ.get("TELEGRAM_URL", "") or (
    f"https://t.me/{TELEGRAM_CHAT_ID.lstrip('@')}" if TELEGRAM_CHAT_ID.startswith("@") else "")
# alertas por produto (mensagens privadas do bot): chave para cifrar os números das conversas
ALERTS_KEY = os.environ.get("ALERTS_KEY", "")
TELEGRAM_BOT_USERNAME = os.environ.get("TELEGRAM_BOT_USERNAME", "")
TELEGRAM_MIN_DISCOUNT_PCT = _float("TELEGRAM_MIN_DISCOUNT_PCT", 25.0)
TELEGRAM_MAX_PER_CYCLE = _int("TELEGRAM_MAX_PER_CYCLE", 15)
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "https://promobot.store")  # endereço público da app

# Responsável pelo site, que o mantém (aparece nos Termos e na Privacidade)
OWNER_NAME = os.environ.get("OWNER_NAME", SITE_NAME)
OWNER_URL = os.environ.get("OWNER_URL", "")  # página de contactos do responsável (opcional)
OWNER_NIF = os.environ.get("OWNER_NIF", "")
OWNER_ADDRESS = os.environ.get("OWNER_ADDRESS", "")
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "promobot011@gmail.com")  # email de contacto do PromoBot
# Quem desenvolveu a app (crédito no rodapé)
DEVELOPER_NAME = os.environ.get("DEVELOPER_NAME", "")
DEVELOPER_URL = os.environ.get("DEVELOPER_URL", "")
DEVELOPER_INSTAGRAM = os.environ.get("DEVELOPER_INSTAGRAM", "")
# Estatísticas de visitas (Cloudflare Web Analytics: sem cookies). Vazio = desligado.
CF_BEACON_TOKEN = os.environ.get("CF_BEACON_TOKEN", "")
# Instagram do PromoBot (cabeçalho e rodapé)
INSTAGRAM_URL = os.environ.get("INSTAGRAM_URL", "https://www.instagram.com/promobot011/")
LEGAL_UPDATED = os.environ.get("LEGAL_UPDATED", "7 de dezembro de 2026")
# Google AdSense (anúncios). Vazio = sem anúncios. O aviso de consentimento (RGPD) é o do
# próprio Google, configurado no AdSense em «Privacidade e mensagens».
ADSENSE_CLIENT = os.environ.get("ADSENSE_CLIENT", "ca-pub-6729579815744529")

# Apoiar o PromoBot (donativos). Os botões só aparecem se estiverem preenchidos.
SUPPORT_URL = os.environ.get("SUPPORT_URL", "")  # ex.: https://ko-fi.com/promobot ou https://buymeacoffee.com/promobot
SUPPORT_LABEL = os.environ.get("SUPPORT_LABEL", "Apoiar com MB WAY ou cartão")
SUPPORT_KOFI_URL = os.environ.get("SUPPORT_KOFI_URL", "")  # alternativa (Ko-fi), mostrada por baixo do botão principal
SUPPORT_MBWAY = os.environ.get("SUPPORT_MBWAY", "")  # número MB WAY (opcional; fica público na página Apoiar)

# Patrocínios: lista de destaques pagos num ficheiro JSON (ver patrocinios.exemplo.json)
SPONSORS_FILE = os.environ.get(
    "SPONSORS_FILE", os.path.join(os.path.dirname(DATABASE_PATH) or ".", "patrocinios.json"))
ADVERTISE_URL = os.environ.get("ADVERTISE_URL", "") or OWNER_URL or DEVELOPER_INSTAGRAM  # onde as marcas nos contactam

# Preços dos destaques mostrados em /anunciar (texto livre; vazio = «Sob consulta»)
SPONSOR_PRICE_HOME = os.environ.get("SPONSOR_PRICE_HOME", "")    # ex.: 15 € / semana
SPONSOR_PRICE_STORE = os.environ.get("SPONSOR_PRICE_STORE", "")  # ex.: 8 € / semana
SPONSOR_SLOTS = _int("SPONSOR_SLOTS", 3)  # destaques por página

# Site estático (GitHub Pages): o robô corre no GitHub Actions e publica páginas já feitas.
# Sem servidor, desligam-se as partes que precisam dele (seguir produtos, formulário de pedidos, contagens).
STATIC_SITE = os.environ.get("STATIC_SITE", "0") == "1"
