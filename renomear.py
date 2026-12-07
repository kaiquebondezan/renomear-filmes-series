r"""Renomeia pastas de filmes e séries para: Título em inglês (ano) {imdb-ttXXXXXXX}

Uso:
  py renomear.py D:\Plex\Filmes             organiza tudo que já está na pasta
  py renomear.py D:\Plex\Filmes --refazer   idem, incluindo as pastas que já estão no padrão
  py renomear.py "%F" "%K"                  chamado pelo qBittorrent ao concluir
"""
import json, logging, os, re, shutil, sys, time, unicodedata
import urllib.parse, urllib.request

# ---- configure aqui ----
RAIZES = {r"D:\Plex\Filmes": "movie", r"D:\Plex\Series": "tv"}  # pasta -> "movie" (filmes) ou "tv" (séries)
QBIT = "http://localhost:8080/api/v2"  # Interface Web do qBittorrent
# ------------------------

FORMATO = re.compile(r".+ \(\d{4}\) \{imdb-tt\d+\}")

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", handlers=[
    logging.FileHandler(os.path.join(os.path.dirname(os.path.abspath(__file__)), "renomear.log"), encoding="utf-8")])

os.system("")  # liga as cores no console do Windows
sys.stdout.reconfigure(encoding="utf-8")  # "→" e títulos em japonês não quebram se a saída for redirecionada
CINZA, VERDE, AMARELO, VERMELHO, NEGRITO, FIM = "\033[90m", "\033[32m", "\033[33m", "\033[31m", "\033[1m", "\033[0m"


def log(msg, tela=None):
    """Caminho completo no renomear.log; versão enxuta e colorida na tela."""
    logging.info(msg)
    print(tela or msg)


def chave_tmdb():
    """Variável de ambiente; se o processo não a herdou (qBittorrent aberto antes do setx), lê do registro."""
    if chave := os.environ.get("TMDB_KEY"):
        return chave
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
        return winreg.QueryValueEx(h, "TMDB_KEY")[0]


def tmdb(path, **params):
    q = urllib.parse.urlencode({"api_key": chave_tmdb(), "language": "pt-BR", **params})
    with urllib.request.urlopen(f"https://api.themoviedb.org/3{path}?{q}", timeout=15) as r:
        return json.load(r)


def termo_busca(nome):
    """'Furiosa.2024.2160p.WEB-DL' -> ('Furiosa', '2024'); 'From.S03E01.1080p' -> ('From', None)"""
    nome = re.sub(r"[._]", " ", nome)
    m = re.match(r"(.+?)[\s(\[-]*\b((?:19|20)\d{2}|S\d{1,2}(?:E\d+)?|\d{3,4}p)\b", nome, re.I)
    if not m:
        return nome.strip(" -"), None
    return m[1].strip(" -"), m[2] if m[2].isdigit() else None


def norm(s):
    """'O Mundo Perdido!' -> 'omundoperdido' (sem acento, caixa, pontuação)"""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


def original(r):
    return r.get("original_title") or r.get("original_name")


def data(r):
    return r.get("release_date") or r.get("first_air_date") or ""


def escolher(nome, tipo, raiz):
    """Devolve o novo nome da pasta, ou None se não achou / você pulou."""
    if m := re.search(r"imdb-(tt\d+)", nome):
        res = tmdb(f"/find/{m[1]}", external_source="imdb_id")[f"{tipo}_results"]
    else:
        termo, ano = termo_busca(nome)
        # série que já tem pasta organizada (episódio novo de "From" -> "From (2022) {imdb-...}")
        existentes = [p for p in os.listdir(raiz)
                      if FORMATO.fullmatch(p) and p.rsplit(" (", 1)[0].casefold() == termo.casefold()]
        if len(existentes) == 1:
            return existentes[0]
        while True:
            filtro = {("year" if tipo == "movie" else "first_air_date_year"): ano} if ano else {}
            res = tmdb(f"/search/{tipo}", query=termo, **filtro)["results"]
            if res:
                break
            if ano:  # ano do nome pode estar errado: tenta sem
                ano = None
                continue
            termo = input(f"\nNada encontrado para '{termo}' ({nome}). Outro termo (Enter pula): ").strip()
            if not termo:
                return None
        # só fica com quem tem o nome exato, no título original OU no pt-BR ("Guerra Civil" = Civil War e
        # também um filme cujo original é "Guerra Civil": os dois aparecem e você escolhe)
        alvo = norm(termo)
        exatos = [r for r in res if alvo and alvo in (norm(original(r)), norm(r.get("title") or r.get("name")))]
        res = (exatos or res)[:5]
    if not res:
        return None

    r = res[0]
    if len(res) > 1:
        print(f"{NEGRITO}{nome}{FIM}")
        for i, op in enumerate(res, 1):
            pt = op.get("title") or op.get("name")
            extra = f"  {CINZA}{pt}{FIM}" if norm(pt) != norm(original(op)) else ""
            print(f"  {AMARELO}{i}{FIM}  {original(op)} ({data(op)[:4]}){extra}")
        while True:
            esc = input(f"  {AMARELO}Qual? (Enter pula):{FIM} ").strip()
            if not esc:
                return None
            if esc.isdigit() and 1 <= int(esc) <= len(res):
                r = res[int(esc) - 1]
                break

    # título em inglês + id do IMDb numa chamada só (sem tradução em inglês, o TMDB devolve o original)
    det = tmdb(f"/{tipo}/{r['id']}", language="en-US", append_to_response="external_ids")
    imdb = det["external_ids"].get("imdb_id")
    if not (imdb and data(det)):
        log(f"SEM IMDB/ANO no TMDB: {original(r)} (id {r['id']})",
            f"  {AMARELO}! {original(r)} não tem IMDb ou ano no TMDB{FIM}")
        return None
    titulo = re.sub(r'[<>:"/\\|?*]', "", det.get("title") or det.get("name") or original(r)).strip(" .")
    return f"{titulo} ({data(det)[:4]}) {{imdb-{imdb}}}"


def planejar(item, raiz, tipo):
    """item = nome direto dentro da raiz (pasta, ou arquivo solto de torrent de 1 arquivo)."""
    if FORMATO.fullmatch(item) and "--refazer" not in sys.argv:
        return None
    origem = os.path.join(raiz, item)
    arquivo = os.path.isfile(origem)
    print(f"{CINZA}verificando {item}...{FIM}", end="\r", flush=True)  # some quando termina
    novo = escolher(os.path.splitext(item)[0] if arquivo else item, tipo, raiz)
    print("\033[2K", end="")
    if not novo:
        log(f"PULADO: {origem}", f"{CINZA}{item}{FIM}\n  {AMARELO}↷ pulado{FIM}\n")
        return None
    if novo == item:  # já está certo
        return None
    print(f"{CINZA}{item}{FIM}\n  {VERDE}→ {novo}{FIM}\n")
    destino = os.path.join(raiz, novo, item) if arquivo else os.path.join(raiz, novo)
    return origem, destino


def renomear(origem, destino):
    """Só renomeia, nunca copia: shutil.move copiaria o arquivo inteiro quando ele está em uso.
    Se o arquivo estiver preso (qBittorrent, antivírus, player), tenta de novo por até ~30s."""
    logging.info(f"{origem}  ->  {destino}")  # só no arquivo; a tela já mostrou no planejar
    for _ in range(10):
        try:
            os.rename(origem, destino)
            return print("\033[2K", end="")  # limpa o "tentando de novo", se apareceu
        except PermissionError:
            print(f"{CINZA}arquivo em uso, tentando de novo...{FIM}", end="\r", flush=True)
            time.sleep(3)
    os.rename(origem, destino)  # última tentativa: se falhar, o erro aparece e nada foi mexido


def mover(origem, destino):
    """Renomeia; se o destino já existe (episódio novo de série), mescla sem sobrescrever nada."""
    if os.path.normcase(origem) == os.path.normcase(destino):  # só muda maiúscula: "resident evil" -> "Resident Evil"
        return renomear(origem, destino)
    if not os.path.exists(destino):
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        return renomear(origem, destino)
    if not (os.path.isdir(origem) and os.path.isdir(destino)):
        return log(f"CONFLITO, já existe {destino}; mantido {origem}",
                   f"  {AMARELO}! já existe {os.path.basename(destino)}, mantido onde estava{FIM}")
    for nome in os.listdir(origem):
        mover(os.path.join(origem, nome), os.path.join(destino, nome))
    if not os.listdir(origem):
        os.rmdir(origem)


def achar_raiz(alvo):
    """-> (raiz, tipo, item dentro da raiz ou None se o alvo é a própria raiz)"""
    alvo = os.path.normpath(alvo)
    for raiz, tipo in RAIZES.items():
        a, r = os.path.normcase(alvo), os.path.normcase(raiz)
        if a == r:
            return raiz, tipo, None
        if a.startswith(r + os.sep):
            return raiz, tipo, alvo[len(raiz) + 1:].split(os.sep)[0]
    return None


def main():
    achado = achar_raiz(sys.argv[1])
    if not achado:
        return  # download fora das pastas configuradas: ignora
    raiz, tipo, item = achado

    if item is None:  # modo manual: organiza a pasta inteira
        for item in sorted(os.listdir(raiz)):
            if os.path.isdir(os.path.join(raiz, item)) and (plano := planejar(item, raiz, tipo)):
                mover(*plano)
        return

    plano = planejar(item, raiz, tipo)  # modo qBittorrent
    if not plano:
        return
    req = urllib.request.Request(f"{QBIT}/torrents/delete", method="POST", data=urllib.parse.urlencode(
        {"hashes": sys.argv[2], "deleteFiles": "false"}).encode())
    urllib.request.urlopen(req, timeout=10).close()
    mover(*plano)  # se o qBittorrent ainda não soltou os arquivos, renomear() espera


if __name__ == "__main__":
    if sys.argv[1:] == ["--teste"]:
        assert termo_busca("Furiosa.2024.2160p.WEB-DL") == ("Furiosa", "2024")
        assert termo_busca("Furiosa - Uma Saga Mad Max 2024 WEB-DL 2160p x265 DV HDR DUAL 5.1") == ("Furiosa - Uma Saga Mad Max", "2024")
        assert termo_busca("From.S03E01.1080p.WEB.h264") == ("From", None)
        assert termo_busca("Os cavaleiros do zodiaco (1986)") == ("Os cavaleiros do zodiaco", "1986")
        assert termo_busca("1917 (2019)") == ("1917", "2019")
        assert termo_busca("evil dead 2026") == ("evil dead", "2026")
        assert termo_busca("Lost") == ("Lost", None)
        assert norm("FROM") == norm("From") and norm("Os Cavaleiros do Zodíaco!") == norm("os cavaleiros do zodiaco")
        assert achar_raiz(r"d:\plex\filmes") == (r"D:\Plex\Filmes", "movie", None)
        assert achar_raiz(r"D:\Plex\Series\From\S03\ep1.mkv") == (r"D:\Plex\Series", "tv", "From")
        assert achar_raiz(r"D:\Plex\Temp\x") is None
        import tempfile
        t = tempfile.mkdtemp()
        os.makedirs(os.path.join(t, "resident evil", "sub"))
        mover(os.path.join(t, "resident evil"), os.path.join(t, "Resident Evil"))
        assert os.listdir(t) == ["Resident Evil"] and os.listdir(os.path.join(t, "Resident Evil")) == ["sub"]
        # arquivo preso (como o qBittorrent faz): espera soltar e renomeia, sem copiar
        import threading
        preso = open(os.path.join(t, "Resident Evil", "filme.mkv"), "w")
        threading.Timer(2, preso.close).start()
        renomear(os.path.join(t, "Resident Evil"), os.path.join(t, "Resident Evil (2026)"))
        assert os.listdir(t) == ["Resident Evil (2026)"]
        shutil.rmtree(t)
        print("ok")
        sys.exit()
    try:
        main()
    except Exception as e:
        logging.exception("ERRO")
        print(f"{VERMELHO}Erro: {e}{FIM}")
        input("\nDeu erro (detalhes no renomear.log). Enter para fechar.")
