# epo-optika-signo-rekonilo

[中文](#中文) · [Esperanto](#esperanto)

把一批扫描图转写成可以检索、逐页核对的纯文本。每张图对应一个 `.txt` 文件，保留原文件名和目录层次。

La programo transskribas la tekston de skanitaj paĝoj. Por ĉiu bildo ĝi konservas apartan dosieron `.txt`, tiel ke vi povas serĉi en la tekstoj kaj facile retrovi la originalan paĝon.

## 中文

### 为什么写这个程序

我在整理馆藏扫描件时，曾把批量转写的工作交给 AI 编程助手。其中一项任务是把世界语期刊《La Revuo Orienta》逐页转成文本。我希望搜到一个人名后，能马上找到它出现在哪一期、哪一页，打开扫描图核对原文。

我用的是可以在本地运行的通用多模态大模型。把整页扫描图交给它，再用几句话说明哪些文字要保留、按什么顺序抄录、遇到没有正文的插图页怎么办，就能得到一份可供检索的初稿。这样一来，我就省下了为这批材料单独配置 OCR 引擎、处理分栏的工夫。

换一批材料，遍历目录、保存结果、中断后接着做、找出失败的页面，这些工作还得再做一遍。我把这部分流程整理成了这个程序。现在只需连接模型服务，使用时不需要编程助手参与。

### 先试几页

**程序界面为中文。便携包只包含客户端，模型和推理服务需要另行准备。** 图片会发往你填写的服务器。处理不宜外传的材料时，请确认服务在本机运行，且不会把请求转发到外部。

1. **启动模型服务。** 加载支持图片输入的模型。服务需提供 OpenAI 兼容的 `GET /v1/models` 和 `POST /v1/chat/completions`，并能接收 `image_url` 中的 Base64 数据。界面没有填写 API 密钥的选项。
2. **启动程序。** 在 Windows 10 或更新版本（x64）上，解压[便携包](https://github.com/Esperanta-Intelekto/epo-optika-signo-rekonilo/releases)，双击 `epo-optika-signo-rekonilo.exe`。也可以[从源码运行](#development)。
3. **选几张有代表性的图。** 把普通正文、双栏页、带小字或印迹模糊的页面放进同一个测试目录。指定这个输入目录，另选一个空目录存放文本。程序会递归扫描子目录，支持 JPEG、PNG、GIF、WebP、BMP 和 TIFF。PDF 请先按页导出为图片。
4. **填写「AI 服务器地址」**，例如 `http://127.0.0.1:1234`，端口以实际服务为准。点击「连接并探测模型」，选择能读图的模型，再点击「开始任务」。
5. **对照原图检查输出。** 默认提示词要求逐字转写，不翻译、不概括，保留标题、分栏和段落。对于没有可读正文的图片，模型应输出以 `[IMAGE]` 开头的一行简短说明。可在「OCR 提示词」中修改这些要求。

### 如何找回原页

假设输入目录中的期刊按年份和期号存放。下面两个文件的主文件名相同，输出仍能区分。

| 输入目录下的图片 | 输出目录下的文本 |
| --- | --- |
| `1932/03/012.jpg` | `1932/03/012.jpg.txt` |
| `1932/03/012.png` | `1932/03/012.png.txt` |

在文本中搜到人名后，去掉路径末尾的 `.txt`，就能在输入目录中找到对应的扫描图。

### 继续、重试和重新转写

| 遇到的情况 | 怎么做 |
| --- | --- |
| 任务中途停了 | 用原来的输入、输出目录重新开始。程序会跳过已有非空文本的图片。 |
| 个别请求失败 | 其他图片会继续处理。查看日志，处理问题后点击「重试失败项」。 |
| 想换模型、改提示词或比较两次结果 | 换一个空的输出目录。否则已有的非空文本会被跳过。 |
| 页面很密，模型漏字或只抄了半页 | 检查缩图设置和最大输出长度。默认会把长边超过 2000 像素的图等比缩小。启用「上下文自动适配」时，遇到超限还可能降低输出上限或进一步缩图重试。 |

**有了文本文件，仍可能漏掉整栏。** 模型也可能把原刊的错字改成常见拼法，或在模糊处补出看似合理的词。这些情况通常不会触发失败重试。处理世界语旧刊时，建议重点核对人名、日期、栏末与下一栏的衔接，以及 `ĉ ĝ ĥ ĵ ŝ ŭ`。用于引用或词频统计前，请先评估转写误差。

## Esperanto

### Kiel ekestis la programo

Dum la prilaborado de skanaĵoj el muzea kolekto mi uzis programadan asistanton bazitan sur artefarita intelekto. Unu el la taskoj estis transskribi la revuon *La Revuo Orienta* paĝon post paĝo. Mi volis povi serĉi personan nomon en la tuta kolekto, tuj ekscii, en kiu numero kaj sur kiu paĝo ĝi aperas, kaj kontroli la tekston laŭ la skanaĵo.

Mi uzis ĝeneralcelan multmodalan lingvomodelon, kiu povas legi bildojn kaj funkcii en la propra komputilo. Mi povis sendi al ĝi tutan paĝon kaj per kelkaj frazoj klarigi, kion transskribi, en kiu ordo legi la kolumnojn kaj kiel trakti paĝon kun nura ilustraĵo. Tiel mi ricevis unuan version de la teksto, en kiu mi jam povis serĉi. Mi ŝparis al mi la laboron instali apartan programon por optika signorekono kaj verki skripton por kunigi la tekstojn de la kolumnoj.

Ĉe ĉiu nova aro da skanaĵoj ripetiĝis la samaj taskoj. Necesis trairi la dosierujojn, konservi la tekstojn, rekomenci post interrompo kaj trovi la paĝojn, kies transskribo malsukcesis. Tiujn taskojn nun plenumas ĉi tiu programo. Por uzi ĝin vi ne bezonas la programadan asistanton.

### Provu unue per kelkaj paĝoj

**La interfaco estas en la ĉina. La portebla pakaĵo enhavas nur la klientan programon.** Vi mem devas disponigi la modelon kaj la servilon. La programo sendas la bildojn al la indikita servilo. Se la materialo devas resti en via komputilo, kontrolu, ke la servilo funkcias loke kaj ne plusendas la petojn al ekstera servo.

1. **Lanĉu la servilon** kaj ŝargu modelon kapablan legi bildojn. La servilo devas subteni la petojn `GET /v1/models` kaj `POST /v1/chat/completions` laŭ la OpenAI-API kaj akcepti bildojn koditajn per Base64 en la kampo `image_url`. La interfaco ne havas kampon por API-ŝlosilo.
2. **Lanĉu la programon.** Se vi uzas 64-bitan Vindozon 10 aŭ pli novan, malpaku la [porteblan version](https://github.com/Esperanta-Intelekto/epo-optika-signo-rekonilo/releases) kaj duoble alklaku `epo-optika-signo-rekonilo.exe`. Vi povas ankaŭ [ruli la programon el la fontkodo](#development).
3. **Elektu kelkajn paĝojn por provo.** Inkluzivu ordinaran paĝon, dukolumnan paĝon kaj paĝon kun etaj aŭ svagaj literoj. Indiku la dosierujon de la bildoj (输入目录) kaj apartan malplenan dosierujon por la tekstoj (输出目录). La programo serĉas ankaŭ en ĉiuj subdosierujoj. Ĝi akceptas bildojn en la formatoj JPEG, PNG, GIF, WebP, BMP kaj TIFF. Se vi havas PDF-dosieron, unue konservu ĉiun paĝon kiel apartan bildon.
4. **Enigu la adreson de la servilo** (AI 服务器地址), ekzemple `http://127.0.0.1:1234`. Anstataŭigu 1234 per la pordnumero de via servilo. Alklaku **连接并探测模型** por listigi la modelojn, elektu modelon kapablan legi bildojn kaj alklaku **开始任务** por komenci.
5. **Komparu la tekstojn kun la skanaĵoj.** La defaŭlta instrukcio petas la modelon transskribi la tekston laŭlitere, konservi la titolojn kaj la dividon en kolumnojn kaj alineojn, sen traduko aŭ resumo. Se mankas legebla ĉefteksto, la modelo laŭ la instrukcio donu mallongan priskribon en unu linio komenciĝanta per `[IMAGE]`. Vi povas ŝanĝi la instrukcion en la kampo **OCR 提示词**.

### Kiel retrovi la paĝon

Se vi ordigis la skanaĵojn laŭ jaro kaj numero de la revuo, la tekstoj sekvos la saman ordon. La dosiernomoj konservas eĉ la originan finaĵon.

| Bildo en la eniga dosierujo | Teksto en la eliga dosierujo |
| --- | --- |
| `1932/03/012.jpg` | `1932/03/012.jpg.txt` |
| `1932/03/012.png` | `1932/03/012.png.txt` |

Trovinte nomon en la teksto, forigu la finan `.txt` de la relativa dosiervojo por retrovi la bildon en la eniga dosierujo.

### Kiel daŭrigi aŭ ripeti la laboron

| Situacio | Kion fari |
| --- | --- |
| La laboro interrompiĝis. | Rekomencu kun la samaj dosierujoj. La programo preterlasos ĉiun bildon, por kiu jam ekzistas nemalplena tekstdosiero. |
| Kelkaj petoj malsukcesis. | La programo plu traktas la aliajn bildojn. Kontrolu la protokolon, solvu la problemon kaj alklaku **重试失败项** por reprovi. |
| Vi volas kompari modelojn aŭ instrukciojn. | Elektu novan, malplenan eligan dosierujon por ke la programo denove traktu ĉiujn bildojn. |
| Mankas teksto sur dense presita paĝo. | Kontrolu la bildograndon kaj la limon de la respondolongo. Defaŭlte la programo reduktas bildojn, kies pli longa flanko superas 2 000 rastrumerojn. Se la peto superas la kuntekstan limon kaj **上下文自动适配** estas aktiva, la programo povas reprovi kun pli mallonga permesata respondo aŭ kun eĉ pli malgranda bildo. |

**Eĉ se la tekstdosiero ekzistas, tuta kolumno povas manki.** La modelo povas ankaŭ silente korekti preseraron aŭ diveni vorton tie, kie la literoj apenaŭ videblas. Tiaj eraroj kutime ne kaŭzas aŭtomatan reprovon. Ĉe malnovaj Esperanto-revuoj kontrolu precipe la proprajn nomojn, la datojn, la transiron inter kolumnoj kaj la literojn `ĉ ĝ ĥ ĵ ŝ ŭ`. Antaŭ ol citi la tekston aŭ kalkuli vortoftecojn, taksu la erarojn de la transskribo.

<a id="development"></a>

## 源码与测试 · Fontkodo kaj testoj

使用带有 Tkinter 的 Python 3，在项目根目录运行以下命令。  
Uzu Python 3 kun Tkinter kaj rulu la jenajn komandojn en la radika dosierujo de la projekto.

```sh
python -m pip install Pillow
python main.py
```

以下自测覆盖程序逻辑、HTTP 通信和上下文适配。识别准确率需另用有人工校对文本的样页评估。  
La jenaj testoj kontrolas la programlogikon, la komunikadon per HTTP kaj la adaptiĝon al la kunteksta limo. Por taksi la precizecon de la transskribo, komparu la rezultojn kun mane kontrolitaj tekstoj de specimenaj paĝoj.

```sh
python selftest.py
python selftest_http.py
python selftest_adapt.py
```

在 Windows 上运行 `build_portable.bat` 可构建便携版，输出到 `dist\epo-optika-signo-rekonilo\`。  
Por krei la porteblan version en Vindozo, rulu `build_portable.bat`. La rezulto troviĝos en `dist\epo-optika-signo-rekonilo\`.

## 关于代码 · Pri la kodo

大部分代码由 AI 编程助手生成。我只做了有限的人工检查、测试和调整。欢迎提交问题报告或改进建议。报告转写问题时，请注明模型、推理服务和相关设置，附上可公开的样图、实际输出和预期文本。

La programada asistanto generis la plej grandan parton de la kodo. Mi mem kontrolis, testis kaj ĝustigis ĝin en limigita amplekso. Raportoj pri eraroj kaj proponoj por plibonigo estas bonvenaj. Por raporti transskriban problemon, bonvolu indiki la modelon, la servilon kaj la koncernajn agordojn. Se eble, aldonu bildon publikigeblan, la ricevitan tekston kaj la atendatan tekston.

## 许可 · Permesilo

© 2026 Briko · [MITNC-1.0](LICENSE)

本项目公开源码，许可对 Anthropic, PBC 及相关方设有专门限制。完整条款见 [LICENSE](LICENSE)。

La fontkodo estas publike legebla. La permesilo enhavas specifajn limigojn rilate al Anthropic, PBC kaj rilataj partioj. La plena teksto troviĝas en [LICENSE](LICENSE).
