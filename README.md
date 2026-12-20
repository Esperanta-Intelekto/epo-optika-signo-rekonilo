# epo-optika-signo-rekognilo

*（v0.1.0 便携包可执行文件：epo-optika-signo-rekognilo.exe / La rulo de la v0.1.0 portebla pako: epo-optika-signo-rekognilo.exe）*

**中文** 一款免安装、便携的批量图像 OCR 工具：指定图像目录，调用任意 OpenAI 兼容推理服务（llama.cpp / llama-swap / vLLM / Ollama 等），把整目录图像批量转写为文本。

**Esperante** Portebla, seninstala ililo por amasa bilda OCR: vi indikas dosierujon da bildoj, kaj la ililo transskribas la tutan dosierujon al teksto per ajn OpenAI-kongruan AI-servilon (llama.cpp, llama-swap, vLLM, Ollama, k.a.).

![界面截图 / skreenshoto de la interfaco](docs/screenshot.png)

（界面语言为中文 / La interfaca lingvo estas la ĉina.）

## 用途 / Celo

**中文**：把成批的扫描页面图像——旧杂志、档案、书籍扫描件等——转写为纯文本语料。本项目的真实场景：把世界语杂志《La Revuo Orienta》逐页转为可检索的文本。工具递归处理目录、镜像子目录结构输出、支持暂停/续传/失败重试，适合数万字到数十万页的长期批处理任务。

**Esperante**: Transskribi amasajn skanitajn paĝbildojn — malnovajn revuojn, arkivajn foliojn, skanitajn librojn k.a. — al pura-teksta korpuso. La reala uzo de ĉi tiu projekto: la esperanta revuo La Revuo Orienta, paĝon post paĝo, al serĉebla teksto. La ililo skanas sinseke, spegulas la dosierujan strukturon en la eligon, kaj supportas paŭzon, daŭrigon kaj reprovon de malsukcesaj paĝoj — taŭga por longdaŭraj amaslaboroj de miloj da paĝoj.

## 为什么用通用多模态模型，而非专门的 OCR 引擎 / Kial ĝenerala multmodala lingva modelino anstataŭ specialigita OCR-motoro

**中文**：识别引擎选用通用多模态语言模型（VLM）而非专门的 OCR 引擎，出于以下考虑：

1. **整页理解，阅读顺序天然正确**：专门 OCR 输出带坐标的文本行，还原多栏版面、页眉页脚、图注脚注的阅读顺序要靠额外的后处理脚本；VLM 把整页当作一张图来读，按提示词直接输出保持栏断与段落结构的纯文本。
2. **混排内容一视同仁**：正文、标题、表格、印章、手写批注、公式……同一模型统一处理，无需为每种内容配置不同管线。
3. **低资源语言友好**：本项目处理的《La Revuo Orienta》是世界语杂志——传统 OCR 引擎对这类小语种的支持往往薄弱甚至缺失，多模态大模型则开箱即用。
4. **部署极简**：复用用户已有的推理服务（llama.cpp / llama-swap / vLLM / Ollama），一个地址、一次调用、一致的纯文本输出；便携工具本身不携带任何识别依赖。

**诚实的代价**：VLM 单页较慢，且在极模糊区域可能"脑补"（幻觉）。本工具以稳定与忠实为先（逐页重试、失败隔离、原子写入、断点续传），用批处理摊薄成本；若你的场景是海量干净印刷体的快速抽取，专门的 OCR 引擎可能更合适。

**Esperante**: La rekona motoro estas ĝenerala multmodala lingva modelino (VLM) anstataŭ specialigita OCR-motoro, pro la jenaj kialoj:

1. **Tutpaĝa kompreno, ĝusta legordo**: specialigita OCR donas tekstliniojn kun koordinatoj; rekonstrui la ordon de kolona aranĝo, paĝkapoj, subskriboj kaj notoj postulas kromajn posttraktadajn skriptojn. La VLM legas la tutan paĝon kiel unu bildon kaj laŭ la prompto eldonas puran tekston konservantan kolumnojn kaj paragrafojn.
2. **Miksita enhavo traktata unuloke**: korpa teksto, titoloj, tabeloj, sigeloj, manuskribaj notoj, formuloj — ĉiuj per la sama modelino, sen apartaj tuboj por ĉiu enhavotipo.
3. **Malriĉaj lingvoj**: ĉi tiu projekto traktas La Revuo Orientan, esperantan revuon — tradiciaj OCR-motoroj ofte malforte aŭ eĉ ne subtenas Esperanton, dum multmodalaj grandaj modelinoj subtenas ĝin sen agordado.
4. **Simpla deplojo**: la ililo reuzas la AI-servilon, kiun la uzanto jam rulas (llama.cpp, llama-swap, vLLM, Ollama) — unu adreso, unu voko, konstanta pura-teksta eligo; la portebla ilo mem ne bezonas ajn lokalan OCR-instalaĵon.

**Sincera kompensilo**: la VLM malpli rapide traktas unu paĝon, kaj povas "plenimagi" (halucini) tre malklarajn areojn. Tial ĉi tiu ililo preferas stabilon kaj fidelon al rapideco (paĝspeca reprovo, erarizolado, atomaj skriboj, daŭripetro), diluante la koston per amaslaboron. Por rapidela ekstrakto de grandaj kvantoj da pura presita teksto, specialigita OCR-motoro verŝajne taŭgas pli.

---

> ## 🤖 关于本项目：vibe coding 产物 / Pri ĉi tiu projekto: produto per vibe coding
>
> **中文**：本软件是作者与 AI 编码代理（agent）协作、以 "vibe coding" 方式整理而成的产物。功能思路来自作者日常工作中交给 agent 处理的真实任务记录（批量图像转文本等），代码主体由代理生成，作者仅做了少量人工校验、测试与调优。
>
> **Esperante**: Ĉi tiu ililo estis kreita per *vibe coding* — AI-koda agentino skribis la plejparton de la kodo, gvidata de la ĉutagaj taskregistriloj de la aŭtoro (amasaj bild-al-teksto laboraĵoj); la aŭtoro kontribuis nur maldetalan manan kontrolon, testadon kaj ĝustigon.
>
> **中文**：它运行稳定，通过了作者编写的全部 65 项自测；但**未经严格、系统的专业人工代码审查**，可能存在缺陷、冗余或不规范的写法。
>
> **Esperante**: Ĝi rulas stabile kaj trapasas ĉiujn 65 memtestojn de la aŭtoro, sed ĝi **ne trapasis striktan, sisteman profesian homan revizion** de la kodo kaj povas enhavi defektojn, redundecon aŭ neidiomajn stilojn.
>
> 🙏 **中文**：如果您熟悉 Python / Tkinter / PyInstaller / OpenAI 兼容接口，恳请您抽几分钟读一读代码，不吝指出问题——一个 issue、一句纠正、一个 PR，都是莫大的帮助。先行谢过。
>
> 🙏 **Esperante**: Se vi konas Python / Tkinter / PyInstaller / OpenAI-kongruajn API-ojn, bonvolu spendi kelkajn minutojn pri la kodo kaj sentime noti ajn eraron — issue, korekto aŭ pull request, ĉio estos granda helpo. Antaŭe grandan dankon.

## 功能 / Ecoj

- 递归扫描图像目录，输出镜像子目录结构；img5.jpg → img5.jpg.txt，同名不同扩展名互不覆盖 / Sinsekanta skano de la eniga dosierujo kun spegula eliga strukturo; img5.jpg → img5.jpg.txt — samnomaj dosieroj kun malsamaj etendaĵoj neniam superskribas unu la alian
- 并发工作线程（1–16），暂停 / 继续 / 停止；断点续传（跳过已有非空结果）；原子写入 / Agordigeblaj labor-fadenoj (1–16), paŭzo / daŭrigo / haltigo; daŭripetro (preteratentado de jam finitaj paĝoj); atomaj skriboj
- 逐图失败隔离，失败项一键重试；错误自动分类（上下文超限 / 超时 / 证书 / 限流 / 认证等）/ Ĉiu-bilda erarizolado kun unu-klaka reprovo de malsukcesaj eroj; aŭtomata erar-klasifikado (kunteksto-limo, temouto, atestilo, petolimo, aŭtentigo, k.a.)
- 上下文自动适配：超限时自动调小最大 tokens / 缩小图像逐级重试（可关闭）/ Kunteksta aŭtomata adapto: super la limo, malpliigas la maksimumajn tokenojn / la bildgrandon kaj reprovas (HAVEBLAS MALŜALTUI)
- 可选"跳过 HTTPS 证书验证"（自签证书的内网服务器）/ HAVEBLAS forlasi la HTTPS-atestila validigo (por memsubskribitaj retaj serviloj)
- 并发感知的实时进度 / ETA / 速度；GUI 日志 + 轮转落盘日志 / Progres-, ETA- kaj rapid-indikoj konsciaj pri kongureco; GUI-protokolo + ruliĝanta dosiera protokolo

## 使用 / Uzo

- 便携版（推荐）：下载 Release 中的 zip，解压后双击 epo-optika-signo-rekognilo.exe（Windows 10+ x64，无需安装）/ Portebla versio (rekomendata): elŝutu la zonon el Releases, elpaku ĝin, duoble alklaku epo-optika-signo-rekognilo.exe (Windows 10+ x64, sen instalado)
- 源码运行：需 Python 3.x（含 tkinter）与 Pillow：python main.py / El fontkodo: bezonas Python 3.x (kun tkinter) kaj Pillow, poste: python main.py
- 流程：填输入/输出目录与服务器地址 → "连接并探测模型" → 选模型 → "开始任务" / Procezo: plenigu la enigan/eligan dosierujon kaj la servilan adreson → "连接并探测模型" → elekti modelon → "开始任务"

## 构建 / Konstruo

双击 build_portable.bat（自动安装 PyInstaller，产物在 `dist\epo-optika-signo-rekognilo\`）/ Duoble alklaku build_portable.bat (aŭtomate instalas PyInstaller; la eligo troviĝas en `dist\epo-optika-signo-rekognilo\`).

## 测试 / Testado

```
python selftest.py        # 核心逻辑 41 项 / kernaj logikoj, 41 kontroloj
python selftest_http.py   # HTTP 集成 10 项 / HTTP-integritaj testoj, 10 kontroloj
python selftest_adapt.py  # 上下文适配 14 项 / kunteksta adapto, 14 kontroloj
```

## 项目结构 / Projekta strukturo

```
main.py            入口 / enirpunkto
app/config.py      配置持久化 / agorddaŭrpreno
app/scanner.py     扫描与输出映射 / skano kaj eliga mapado
app/api_client.py  API 客户端（重试/分类/适配）/ API-kliento (reprovoj, klasifikado, adapto)
app/engine.py      任务引擎（线程池/续传/ETA）/ taska motoro (fadenpulejo, daŭripetro, ETA)
app/gui.py         Tkinter 界面 / Tkinter-interfaco
app/logkit.py      日志 / protokolo
```

## 审查建议关注点 / Kien la revio povas fokusiĝi

- app/engine.py：多线程与锁的使用、暂停/停止的竞态 / uzo de fadenoj kaj ŝlosiloj, racoj de paŭzo/haltigo
- app/api_client.py：错误分类的完备性、重试与退避策略 / completeco de erar-klasifikado, reprova kaj prokrasta strategio
- app/scanner.py：路径处理（大小写、特殊字符）/ dosiervoja manipulado (uskuleco, specialaj signoj)
- app/gui.py：跨线程 Tk 调用是否都经 root.after / ĉu ĉiuj trans-fadenaj Tk-vokoj iras tra root.after

## 许可 / Permesilo

[MITNC-1.0](LICENSE) © 2026 Briko —— MIT 式宽松授权（允许使用、修改、分发、商用），但明确将 Anthropic, PBC 及其关联方、代其行事的人员与产品（Claude、Claude Code 等）排除在授权之外：禁止其将本项目成果用于训练、微调、评估等。属 source-available 许可（非 OSI 开源），GitHub 会将其标记为自定义许可协议。

MITNC-1.0 — permesa MIT-stila permesilo (uzi, modifi, disdoni, eĉ komerce), sed ĝi ekskluzivas Anthropic, PBC, ĝiajn filiojn, personojn agantajn por ĝi, kaj ĝiajn produktojn (Claude, Claude Code, k.a.) de ajnaj rajtoj: ili ne rajtas uzi ĉi tiun verkon por trejnado, fin-trejado, evaluo k.a. Ĝi estas source-available (ne OSI-opensource), kaj GitHub ĝin klasifigos kiel specifa (custom) permesilo.
