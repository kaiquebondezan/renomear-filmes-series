# renomear-filmes-series

Renomeia as pastas de filmes e séries para o padrão que media servers como Plex, Jellyfin, Emby e Kodi reconhecem de primeira:

```
Título em inglês (ano) {imdb-ttXXXXXXX}
```

| Antes | Depois |
|---|---|
| `Efeito colateral (2002)` | `Collateral Damage (2002) {imdb-tt0233469}` |
| `Interestelar (2014) IMAX 1080p BrRip Dual Audio` | `Interstellar (2014) {imdb-tt0816692}` |
| `Furiosa.2024.2160p.WEB-DL.x265` | `Furiosa A Mad Max Saga (2024) {imdb-tt12037194}` |
| `Parasita (2019)` | `Parasite (2019) {imdb-tt6751668}` |
| `From.S03E01.1080p.mkv` *(arquivo solto)* | vai para dentro de `FROM (2022) {imdb-tt9813792}` |

É um script de um arquivo só, sem dependências. Ele busca no [TMDB](https://www.themoviedb.org/) em **pt-BR**, então funciona com pastas salvas com o nome em português. Pode rodar à mão ou sozinho, quando o qBittorrent termina um download.

![Organizando uma pasta de filmes: cada pasta antiga e o nome novo, com aviso quando o ano muda e um resumo no final](docs/organizando.png)

## Como funciona

- Lê o título e o ano do nome da pasta e descarta o resto (`2160p`, `WEB-DL`, `S03E01`...).
- Busca no TMDB e fica só com os resultados cujo nome bate exatamente, pelo título original ou pelo título em pt-BR.
  - **Um resultado:** renomeia direto.
  - **Vários:** mostra as opções com a nota do TMDB; você escolhe com as setas ↑↓ e Enter (ou o número), e Esc pula.
  - **Nenhum:** pede outro termo de busca. Deixando em branco, a pasta é pulada.
- Pastas que já estão no padrão são puladas. Se a pasta já tiver `{imdb-tt...}` no nome, ele usa esse id e não faz a busca.
- Episódio novo de uma série que já está organizada vai direto para a pasta dela, sem perguntar nada.
- Nunca sobrescreve: se já existir um arquivo com o mesmo nome no destino, o arquivo fica onde estava e o conflito vai para o log.
- No final, mostra um resumo: quantas foram renomeadas, quais foram puladas (e por quê) e os conflitos. Tudo também fica registrado no `renomear.log`, na mesma pasta do script.

Quando mais de um título bate, a nota e a quantidade de votos ajudam a separar o filme certo de um homônimo:

![Escolha entre dois filmes chamados Guerra Civil, selecionando com as setas](docs/escolha.png)

## Instalação (Windows)

1. Instale o [Python](https://www.python.org/downloads/) 3.8 ou mais novo.
2. Baixe o `renomear.py` (e, se quiser, o `organizar.bat`) para uma pasta qualquer.
3. Crie uma conta no [TMDB](https://www.themoviedb.org/signup) e pegue a **Chave da API** em *Configurações → API*. Depois rode no terminal:
   ```
   setx TMDB_KEY "sua_chave"
   ```
4. Abra o `renomear.py` e troque as pastas de exemplo pelas suas, no topo do arquivo:
   ```python
   RAIZES = {r"D:\Plex\Filmes": "movie", r"D:\Plex\Series": "tv"}
   ```

## Uso manual

Organiza tudo o que já está numa pasta:

```
py renomear.py D:\Plex\Filmes
py renomear.py D:\Plex\Series
```

Ou dê dois cliques no `organizar.bat`, que roda as duas pastas. Ajuste os caminhos dentro dele também.

Pastas que já estão no padrão são puladas. Para revisar também essas, por exemplo pastas antigas com o nome em português ou organizadas por outra ferramenta, use `--refazer`:

```
py renomear.py D:\Plex\Filmes --refazer
```

> A primeira vez, teste com uma cópia de algumas pastas. O script renomeia direto e só para quando há mais de uma opção.

## Automático com o qBittorrent

Com isso, cada download que termina numa das pastas configuradas é renomeado na hora. Downloads salvos em outros lugares são ignorados. Funciona tanto se você cria a pasta ao adicionar o torrent quanto se o próprio torrent cria a pasta dele.

**1. Ative a Interface Web.** O script pede para o próprio qBittorrent renomear a pasta, assim o torrent continua semeando com o nome novo. Em *Ferramentas → Opções → Interface Web*:
- marque **Interface Web (Controle remoto)**;
- em **Endereço IP**, coloque `127.0.0.1`, para só o seu PC acessar. Deixe a porta em `8080`;
- defina um usuário e uma senha quaisquer;
- marque **Ignorar autenticação para clientes no localhost**.

**2. Configure o programa externo.** Em *Opções → Downloads → Executar programa externo → Ao concluir o torrent*:

```
py "C:\caminho\para\renomear.py" "%F" "%K"
```

Marque também **Mostrar janela do console**, senão a janela de escolha não aparece quando houver mais de uma opção.

Quando um download termina, aparece uma janela assim, que fecha sozinha depois de 5 segundos:

![Janela aberta pelo qBittorrent ao concluir um download, renomeando a pasta](docs/qbittorrent.png)

## Limitações

- Feito para Windows.
- Um título que contém um ano, como *Blade Runner 2049*, é lido errado. A busca não acha e o script pede outro termo.
- Se o TMDB não tiver o título em inglês, a pasta fica com o título original.
- O modo manual não avisa o qBittorrent. Um torrent que ainda está na lista fica com "arquivos ausentes" se a pasta dele for renomeada assim.
- Um episódio cujo torrent cria a própria pasta vai para dentro da pasta da série nessa subpasta. Plex, Jellyfin e Kodi acham do mesmo jeito.

## Créditos

Este projeto usa a API do [TMDB](https://www.themoviedb.org/), mas não é endossado nem certificado pelo TMDB.

## Licença

[MIT](LICENSE)
