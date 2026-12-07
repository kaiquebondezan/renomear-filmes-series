r"""Renomeia pastas de filmes e séries para: Título em inglês (ano) {imdb-ttXXXXXXX}

Uso:
  py renomear.py D:\Plex\Filmes             organiza tudo que já está na pasta
  py renomear.py D:\Plex\Filmes --refazer   idem, incluindo as pastas que já estão no padrão
  py renomear.py "%F" "%K"                  chamado pelo qBittorrent ao concluir
"""
import json, logging, os, re, shutil, sys, time, unicodedata
import urllib.error, urllib.parse, urllib.request

# ---- configure aqui ----
RAIZES = {r"D:\Plex\Filmes": "movie", r"D:\Plex\Series": "tv"}  # pasta -> "movie" (filmes) ou "tv" (séries)
QBIT = "http://localhost:8080/api/v2"  # Interface Web do qBittorrent
# ------------------------

FORMATO = re.compile(r".+ \(\d{4}\) \{imdb-tt\d+\}")
RESUMO = {"renomeadas": 0, "certas": 0, "puladas": [], "conflitos": []}

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", handlers=[
    logging.FileHandler(os.path.join(os.path.dirname(os.path.abspath(__file__)), "renomear.log"), encoding="utf-8")])

os.system("")  # liga as cores no console do Windows
sys.stdout.reconfigure(encoding="utf-8")  # "→" e títulos em japonês não quebram se a saída for redirecionada
CINZA, VERDE, AMARELO, VERMELHO, NEGRITO, FIM = "\033[90m", "\033[32m", "\033[33m", "\033[31m", "\033[1m", "\033[0m"
LIMPA = "\033[2K"  # apaga a linha atual (o "verificando..." que fica por baixo)


class Pulado(Exception):
    """Motivo de pular uma pasta (vai para a tela e para o resumo)."""


class Erro(Exception):
    """Erro com explicação para quem usa, sem traceback."""


def log(msg, tela=None):
    """Caminho completo no renomear.log; versão enxuta e colorida na tela."""
    logging.info(msg)
    print(tela or msg)


def plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def largura(s):
    """Colunas que o texto ocupa no terminal (japonês/chinês ocupam 2 cada)."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def alinhar(s, w):
    return s + " " * (w - largura(s))


def nota(r):
    """'★ 6.8  12 mil votos' — sem a quantidade, um 10.0 com 1 voto parece melhor que o filme certo."""
    v = r.get("vote_count") or 0
    if not v:
        return "sem votos"
    qtd = f"{v / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " mil" if v >= 1000 else str(v)
    return f"★ {r.get('vote_average', 0):.1f}  {qtd} {'voto' if v == 1 else 'votos'}"


def secao(texto):
    print(f"\n{LIMPA}{NEGRITO}━━ {texto} ━━{FIM}\n")


def chave_tmdb():
    """Variável de ambiente; se o processo não a herdou (qBittorrent aberto antes do setx), lê do registro."""
    if chave := os.environ.get("TMDB_KEY"):
        return chave
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
            return winreg.QueryValueEx(h, "TMDB_KEY")[0]
    except FileNotFoundError:
        raise Erro('Chave do TMDB não encontrada.\n  Rode:  setx TMDB_KEY "sua_chave"   (veja o README)') from None


def tmdb(path, **params):
    q = urllib.parse.urlencode({"api_key": chave_tmdb(), "language": "pt-BR", **params})
    try:
        with urllib.request.urlopen(f"https://api.themoviedb.org/3{path}?{q}", timeout=15) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise Erro('Chave do TMDB inválida.\n  Confira em themoviedb.org → Configurações → API e rode:  '
                       'setx TMDB_KEY "sua_chave"') from None
        raise
    except urllib.error.URLError:
        raise Erro("Sem conexão com o TMDB (api.themoviedb.org). Confira a internet e tente de novo.") from None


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


def menu(titulo, opcoes, tecla=None):
    """Setas ↑↓ e Enter escolhem, Esc pula, número escolhe direto. Devolve o índice ou None.
    Ao sair, apaga o menu da tela. `tecla` só existe para o --teste simular o teclado."""
    if tecla is None:
        import msvcrt
        tecla = msvcrt.getwch
    i, n = 0, len(opcoes)
    print(f"{LIMPA}{NEGRITO}{titulo}{FIM}\033[?25l")  # ?25l esconde o cursor
    try:
        while True:
            for j, op in enumerate(opcoes):
                print(f"{LIMPA}  {VERDE}❯{FIM} {NEGRITO}{op}{FIM}" if j == i else f"{LIMPA}    {op}")
            print(f"{LIMPA}  {CINZA}↑↓ escolhe · Enter confirma · Esc pula{FIM}", flush=True)
            k = tecla()
            if k in ("\x00", "\xe0"):  # setas chegam em 2 partes
                k = tecla()
                i = (i - 1) % n if k == "H" else (i + 1) % n if k == "P" else i
            elif k == "\r":
                return i
            elif k == "\x1b":
                return None
            elif k == "\x03":
                raise KeyboardInterrupt
            elif k.isdigit() and 1 <= int(k) <= n:
                return int(k) - 1
            print(f"\033[{n + 1}A", end="")  # volta ao topo da lista para redesenhar
    finally:
        print(f"\033[{n + 2}A\033[J\033[?25h", end="", flush=True)  # apaga título+lista, mostra o cursor


def escolher(nome, tipo, raiz):
    """Devolve o novo nome da pasta. Levanta Pulado com o motivo se não der."""
    if m := re.search(r"imdb-(tt\d+)", nome):
        res = tmdb(f"/find/{m[1]}", external_source="imdb_id")[f"{tipo}_results"]
        if not res:
            raise Pulado(f"{m[1]} não existe no TMDB")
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
            termo = input(f"{LIMPA}{NEGRITO}{nome}{FIM}\n  {AMARELO}Nada encontrado para '{termo}'.{FIM} "
                          f"Outro termo (Enter pula): ").strip()
            print("\033[2A\033[J", end="")  # apaga a pergunta
            if not termo:
                raise Pulado("nada encontrado")
        # só fica com quem tem o nome exato, no título original OU no pt-BR ("Guerra Civil" = Civil War e
        # também um filme cujo original é "Guerra Civil": os dois aparecem e você escolhe)
        alvo = norm(termo)
        exatos = [r for r in res if alvo and alvo in (norm(original(r)), norm(r.get("title") or r.get("name")))]
        res = (exatos or res)[:5]

    r = res[0]
    if len(res) > 1:
        col1 = [f"{original(op)} ({data(op)[:4]})" for op in res]
        col2 = [pt if norm(pt := op.get("title") or op.get("name")) != norm(original(op)) else "" for op in res]
        w1, w2 = max(map(largura, col1)), max(map(largura, col2))
        linhas = [f"{alinhar(a, w1)}  {CINZA}{alinhar(b, w2)}{FIM}  {AMARELO}{nota(op)}{FIM}"
                  for a, b, op in zip(col1, col2, res)]
        # ponytail: linha maior que a janela quebra em duas e o redesenho desalinha; cortar se incomodar
        esc = menu(nome, linhas)
        if esc is None:
            raise Pulado("você pulou")
        r = res[esc]

    # título em inglês + id do IMDb numa chamada só (sem tradução em inglês, o TMDB devolve o original)
    det = tmdb(f"/{tipo}/{r['id']}", language="en-US", append_to_response="external_ids")
    imdb = det["external_ids"].get("imdb_id")
    if not (imdb and data(det)):
        raise Pulado(f"{original(r)} não tem IMDb ou ano no TMDB")
    titulo = re.sub(r'[<>:"/\\|?*]', "", det.get("title") or det.get("name") or original(r)).strip(" .")
    return f"{titulo} ({data(det)[:4]}) {{imdb-{imdb}}}"


def planejar(item, raiz, tipo, prog=""):
    """item = nome direto dentro da raiz (pasta, ou arquivo solto de torrent de 1 arquivo)."""
    origem = os.path.join(raiz, item)
    arquivo = os.path.isfile(origem)
    print(f"{LIMPA}{CINZA}{prog}verificando {item}...{FIM}", end="\r", flush=True)  # some quando termina
    try:
        novo = escolher(os.path.splitext(item)[0] if arquivo else item, tipo, raiz)
    except Pulado as p:
        RESUMO["puladas"].append(item)
        log(f"PULADO ({p}): {origem}", f"{LIMPA}{CINZA}{item}{FIM}\n  {AMARELO}↷ pulado: {p}{FIM}\n")
        return None
    print(LIMPA, end="")
    if novo == item:
        RESUMO["certas"] += 1
        return None

    avisos = []
    ano_antes, ano_depois = termo_busca(item)[1], re.search(r"\((\d{4})\) \{imdb", novo)[1]
    if ano_antes and ano_antes != ano_depois:
        avisos.append(f"{AMARELO}ano {ano_antes} → {ano_depois}{FIM}")
    if os.path.exists(os.path.join(raiz, novo)) and os.path.normcase(novo) != os.path.normcase(item):
        avisos.append(f"{CINZA}pasta existente{FIM}")
    print(f"{CINZA}{item}{FIM}\n  {VERDE}→ {novo}{FIM}" + ("   " + "  ".join(avisos) if avisos else "") + "\n")
    destino = os.path.join(raiz, novo, item) if arquivo else os.path.join(raiz, novo)
    return origem, destino


def renomear(origem, destino):
    """Só renomeia, nunca copia: shutil.move copiaria o arquivo inteiro quando ele está em uso.
    Se o arquivo estiver preso (qBittorrent, antivírus, player), tenta de novo por até ~30s."""
    logging.info(f"{origem}  ->  {destino}")  # só no arquivo; a tela já mostrou no planejar
    for tentativa in range(11):
        try:
            os.rename(origem, destino)
            return print(LIMPA, end="")  # limpa o "tentando de novo", se apareceu
        except PermissionError:
            if tentativa == 10:
                raise Erro(f"Não consegui renomear: outro programa está usando os arquivos de\n  {origem}\n"
                           f"  Feche o player/media server e rode de novo. Nada foi mexido.") from None
            print(f"{CINZA}arquivo em uso, tentando de novo...{FIM}", end="\r", flush=True)
            time.sleep(3)


def mover(origem, destino):
    """Renomeia; se o destino já existe (episódio novo de série), mescla sem sobrescrever nada."""
    if os.path.normcase(origem) == os.path.normcase(destino):  # só muda maiúscula: "resident evil" -> "Resident Evil"
        return renomear(origem, destino)
    if not os.path.exists(destino):
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        return renomear(origem, destino)
    if not (os.path.isdir(origem) and os.path.isdir(destino)):
        pasta, arq = os.path.basename(os.path.dirname(destino)), os.path.basename(destino)
        RESUMO["conflitos"].append(f"{pasta}: {arq} já existia no destino")
        return log(f"CONFLITO, já existe {destino}; mantido {origem}",
                   f"  {AMARELO}! {arq} já existe no destino, mantido onde estava{FIM}\n")
    for nome in os.listdir(origem):
        mover(os.path.join(origem, nome), os.path.join(destino, nome))
    if not os.listdir(origem):
        os.rmdir(origem)


def qbit(acao, **params):
    host, q = urllib.parse.urlsplit(QBIT).netloc, urllib.parse.urlencode(params)
    req = (urllib.request.Request(f"{QBIT}/torrents/info?{q}") if acao == "info"
           else urllib.request.Request(f"{QBIT}/torrents/{acao}", data=q.encode()))
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r) if acao == "info" else None
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise Erro(f"O qBittorrent ({host}) recusou o acesso.\n  Em Opções → Interface Web, marque "
                       f"\"Ignorar autenticação para clientes no localhost\". Nada foi renomeado.") from None
        raise Erro(f"O qBittorrent recusou o pedido ({acao}, erro {e.code}). Nada foi renomeado.") from None
    except urllib.error.URLError:
        raise Erro(f"Não consegui falar com o qBittorrent em {host}.\n"
                   f"  Ative a Interface Web (veja o README). Nada foi renomeado.") from None


def dentro(caminho, pasta):
    return os.path.normcase(caminho + os.sep).startswith(os.path.normcase(pasta + os.sep))


def renomear_no_qbit(hash_, origem, destino, raiz):
    """Quem renomeia é o próprio qBittorrent: ele move os arquivos e continua semeando."""
    t = qbit("info", hashes=hash_)
    if not t:
        raise Erro("Esse torrent não está mais no qBittorrent. Nada foi renomeado.")
    salvo = os.path.normpath(t[0]["save_path"])
    alvo = os.path.join(raiz, os.path.relpath(destino, raiz).split(os.sep)[0])  # raiz\Título (ano) {imdb-...}
    logging.info(f"{origem}  ->  {destino}  (pelo qBittorrent)")
    if (os.path.normcase(salvo) == os.path.normcase(raiz) and os.path.isdir(origem)
            and (not os.path.exists(alvo) or os.path.normcase(alvo) == os.path.normcase(origem))):
        # torrent que cria a própria pasta: renomeia a pasta dentro do torrent
        qbit("renameFolder", hash=hash_, oldPath=os.path.basename(origem), newPath=os.path.basename(alvo))
    else:
        # arquivo solto, pasta criada por você, ou episódio indo para a pasta da série que já existe
        qbit("setLocation", hashes=hash_, location=alvo + salvo[len(origem):] if dentro(salvo, origem) else alvo)
    for _ in range(60):  # o qBittorrent move em segundo plano: espera terminar
        if dentro(os.path.normpath(qbit("info", hashes=hash_)[0]["content_path"]), alvo):
            break
        print(f"{CINZA}qBittorrent movendo os arquivos...{FIM}", end="\r", flush=True)
        time.sleep(1)
    else:
        raise Erro("O qBittorrent ainda não terminou de mover os arquivos. Confira a pasta daqui a pouco.")
    print(LIMPA, end="")
    if os.path.isdir(origem) and not dentro(alvo, origem):
        try:
            os.rmdir(origem)  # pasta criada por você fica vazia depois que o qBittorrent move
        except OSError:
            pass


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


def resumo(segundos):
    r = RESUMO
    tempo = f"{int(segundos // 60)}m{int(segundos % 60):02d}s" if segundos >= 60 else f"{segundos:.0f}s"
    secao(f"Pronto em {tempo}")
    partes = [f"{VERDE}✔ {plural(r['renomeadas'], 'renomeada', 'renomeadas')}{FIM}"]
    if r["puladas"]:
        partes.append(f"{AMARELO}↷ {plural(len(r['puladas']), 'pulada', 'puladas')}{FIM}")
    if r["conflitos"]:
        partes.append(f"{AMARELO}! {plural(len(r['conflitos']), 'conflito', 'conflitos')}{FIM}")
    partes.append(f"{CINZA}{plural(r['certas'], 'já estava certa', 'já estavam certas')}{FIM}")
    print("  " + "   ".join(partes))
    if r["puladas"]:
        print(f"\n  {AMARELO}Puladas:{FIM}    " + f" {CINZA}·{FIM} ".join(r["puladas"]))
    for c in r["conflitos"]:
        print(f"  {AMARELO}Conflito:{FIM}   {c}")


def main():
    inicio = time.time()
    achado = achar_raiz(sys.argv[1])
    if not achado:
        return  # download fora das pastas configuradas: ignora
    raiz, tipo, item = achado

    if item is None:  # modo manual: organiza a pasta inteira
        refazer = "--refazer" in sys.argv
        pastas = sorted(p for p in os.listdir(raiz) if os.path.isdir(os.path.join(raiz, p)))
        fila = [p for p in pastas if refazer or not FORMATO.fullmatch(p)]
        RESUMO["certas"] = len(pastas) - len(fila)
        modo = "modo refazer" if refazer else f"{len(fila)} para organizar"
        secao(f"{os.path.basename(raiz)} · {raiz} · {plural(len(pastas), 'pasta', 'pastas')} · {modo}")
        for n, p in enumerate(fila, 1):
            if plano := planejar(p, raiz, tipo, f"[{n}/{len(fila)}] "):
                conflitos_antes = len(RESUMO["conflitos"])
                mover(*plano)
                RESUMO["renomeadas"] += len(RESUMO["conflitos"]) == conflitos_antes
        resumo(time.time() - inicio)
        return

    secao(f"Download concluído: {item}")  # modo qBittorrent
    if FORMATO.fullmatch(item):
        print(f"  {CINZA}já está organizado{FIM}")
    elif plano := planejar(item, raiz, tipo):
        renomear_no_qbit(sys.argv[2], *plano, raiz)
        print(f"  {VERDE}✔ Renomeado pelo qBittorrent (continua semeando){FIM}")
    print(f"\n{CINZA}Fechando em 5s...{FIM}")
    time.sleep(5)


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
        assert largura("君たち (2023)") == 13
        assert nota({"vote_average": 10, "vote_count": 1}) == "★ 10.0  1 voto"
        assert nota({"vote_average": 6.78, "vote_count": 3240}) == "★ 6.8  3,2 mil votos"
        assert nota({"vote_average": 8, "vote_count": 12000}) == "★ 8.0  12 mil votos"
        assert nota({"vote_count": 0}) == "sem votos"
        assert achar_raiz(r"d:\plex\filmes") == (r"D:\Plex\Filmes", "movie", None)
        assert achar_raiz(r"D:\Plex\Series\From\S03\ep1.mkv") == (r"D:\Plex\Series", "tv", "From")
        assert achar_raiz(r"D:\Plex\Temp\x") is None
        assert dentro(r"D:\Plex\Filmes\X (2020) {imdb-tt1}\a.mkv", r"D:\Plex\Filmes\x (2020) {imdb-tt1}")
        assert not dentro(r"D:\Plex\Filmes\X (2020) {imdb-tt1} extra", r"D:\Plex\Filmes\X (2020) {imdb-tt1}")
        # menu: ↓ ↓ ↑ Enter = 2ª opção; Esc = pula; "3" = 3ª direto
        teclas = iter(["\xe0", "P", "\xe0", "P", "\xe0", "H", "\r", "\x1b", "3"])
        assert menu("t", ["a", "b", "c"], lambda: next(teclas)) == 1
        assert menu("t", ["a", "b", "c"], lambda: next(teclas)) is None
        assert menu("t", ["a", "b", "c"], lambda: next(teclas)) == 2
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
    except Erro as e:
        logging.error(f"ERRO: {e}")
        print(f"\n{LIMPA}{VERMELHO}✖ {e}{FIM}")
        input("\nEnter para fechar.")
    except KeyboardInterrupt:
        print(f"\n{CINZA}Interrompido.{FIM}")
    except Exception as e:
        logging.exception("ERRO")
        print(f"\n{LIMPA}{VERMELHO}✖ Erro inesperado: {e}{FIM}\n  {CINZA}Detalhes no renomear.log{FIM}")
        input("\nEnter para fechar.")
