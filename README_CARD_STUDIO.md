# 阿卡姆印牌姬 · 卡牌设计工坊（`card-studio` 完整特性与差异说明）

> 本文档完整梳理本分支相较于上游 `xziying44/arkham-homebrew`（`master`）的全部新增功能、UI 布局重构、渲染导出升级与工程优化。
> 上游原有 `README.md`、`README_en.md`、`README_ru.md` 均保持原样不动。

---

## 一、UI 布局与工作区交互重构

- **设计系统与明暗主题**：新增统一的设计令牌与配色体系（`arkham-app/src/styles/tokens.css`、`palette.css`、`portal.css`），全面优化暗色/亮色工作区视觉层次与对比度。
- **双模式预览布局（左右分栏 / 上下并排）**：
  - 支持在「左右分栏」与「上下分栏」间一键切换（`workspaceLayout.ts`、`ResizeSplitter.vue`）；在上下分栏模式下，**双面卡正反面并排同屏展示**，点击任一面即可直接切换编辑焦点。
  - 支持拖拽调整预览区宽度/高度、独立缩放与拖动、面板显隐持久化到 `localStorage`，并自动记忆上次打开的卡牌文件（`workspaceSession.ts`）。
  - 完善移动端响应式适配（独立文件树弹窗与全屏预览弹窗）。
- **表单与编辑器交互升级**：
  - **分页式表单结构**：将卡牌编辑整理为「基础信息 / 文本内容 / 插画与素材 / 牌库规则 / TTS」清晰分组，文本区采用 `TextFieldTabs.vue` 切换效果、风味与构筑文本。
  - **可视化专用控件**：新增投入图标类文本式编辑器（`SkillIconEditor.vue`）、特性标签编辑器（`TraitEditor.vue` / `TraitInput.vue`）、卡名独立字体选择器（`CardTitleFontPicker.vue`）、调查员背面区块顺序编辑器（`InvestigatorBackOrder.vue`）、官方图标选择器与图标微调器（`OfficialIconPicker.vue` / `CardIconEditor.vue`）。
  - **富文本符号速查与 `/` 快捷菜单**：新增 `TextIconGrid.vue` 与 `textIconMenu.ts`，正文输入 `/` 即可检索插入各类诡镇图标（如 `/et` 古神、`/cx` 抄本）。
  - **牌库构筑可视化预览**：新增 `DeckPool.vue` 与 BuildQL 规则求值器（`buildql-eval.ts`），实时预览调查员可用牌池。
  - **模板库与自定义模板**：升级 `TemplateGallery.vue` 与 `template-service.ts`，支持按第一季/第二季、卡型与职阶快速创建卡牌，并将当前卡保存为可复用的个人模板。

---

## 二、网页端可视化排版微调与双面一键同步

无需导出到 Photoshop，直接在预览画布上对任意文字进行像素级精修，所有微调均保存在 `.card` 文件的 `layout_overrides` 字段中，不破坏原始文本与自动换行逻辑（`CardLayoutOverlay.vue`、`CardLayoutToolbar.vue`、`bin/text_layout_override.py`）。

- **灵活选区**：点击工具栏 **「排版微调」** 进入编辑模式，支持**单击选中整个文本栏**（卡名、副标题、特性、数值、正文、风味、页脚）或**左键拖拽框选任意局部字词**。
- **精细排版控制**：
  - **一键区域对齐**：在所属卡名栏 / 文本框内一键 `左`、`区域居中`、`右` 对齐；拖拽时支持 `4px` 轻柔居中磁吸（按住 `Alt` 临时关闭）。
  - **流式字号重排与智能推挤**：调整局部字号（`A-` / `A+`）时按真实字体度量自动重排同行与后续文字防止重叠；放大居中独立行时保持上方行不动、自动向下推挤下方行。
  - **全维度微调**：支持拖拽与方向键 `1px`（`Shift + 方向键` `5px`）微移、字距调节、`填满空白`、行距调节、`首字换行`、`合并一行` 与自定义自动折行宽。
- **双面卡正反面一键同步**：
  - 选中当前面任意文本栏后点击 **`同步到反面`** / **`同步到正面`**，自动按文本栏区域与槽位/同名子串重映射对侧字符索引，并按对侧区域宽度比例平滑换算「填满空白」。
  - 支持 **`全部同步到反面/正面`** 一键将当前面全部微调批量同步到对侧。
- **专注微调体验**：支持**单面放大 / 双面并排切换**、**收起/展开下方表单**扩大画布、**鼠标中键**（或 **空格 + 左键**）拖动画布、滚轮缩放，以及 `120ms` 防抖单飞预览刷新队列避免拖拽回弹。

---

## 三、原生浏览器 SVG 矢量预览与 SVG 图标矢量化

- **原生 SVG 矢量文字与矢量图标预览**（`CardVectorLayer.vue`、`bin/vector_preview.py`、`GET /api/font-file/<filename>`）：
  - 预览区升级为「无字底图 + 浏览器原生 `<svg>` 矢量文字与矢量图标叠加层」，任意放大至 300%–500% 仍清晰锐利无锯齿。
- **官方 SVG 图标库与高清渲染**（`bin/card_icons.py`、`bin/build_official_icons.py`、`arkham-app/public/official-icons/`）：
  - 内置官方遭遇组与扩展包矢量图标库，栅格导出时按目标槽位精确尺寸直接光栅化 SVG，彻底告别先缩图再放大导致的模糊发虚。
  - 渲染线程锁升级为 `RLock` 并完整包裹图标、页脚与排版微调流程，修复并发静默渲染偶发导致底部画师与版权页脚消失的问题。

---

## 四、第一季 / 第二季全卡型模板与印刷级排版增强

- **双季模板全覆盖**：完整支持第一季（1.0）与第二季（2.0 / `core_2026`）全卡型制卡，包含第二季直边敌人、地点与调查员模板、印刷级文字留白与标点排版校准（`bin/core_print.py`、`bin/chapter_two_enemy.py`、`bin/printed_footer.py`、`bin/s1_agenda.py`、`bin/s1_gala.py`、`bin/s1_inverted_enemy.py`、`bin/s1_wide.py`）。
- **扩展卡型与机制**：
  - **遭遇小卡**：支持遭遇小卡模板与专用画窗（`bin/encounter_mini.py`、`encounterMini.ts`）。
  - **梦境费用**：支持支援/事件卡梦境费用图标渲染与 `cost: -5` 标准导出（`bin/build_dreaming_cost.py`）。
  - **双面共用插画**：双面地点等卡型支持背面继承正面插画与构图参数（`bin/shared_picture.py`）。
  - **可配置水印**：支持在导出时叠加自定义 SVG 或 FFG 风格水印（`WatermarkControl.vue`、`bin/watermark.py`）。
  - **插画自动避框提取**：提供第一季/第二季卡牌原画自动避框裁切工具链（`bin/auto_crop_illustration.py`、`bin/illustration_crop/`）。

---

## 五、单稿多语言对照、术语表与 AI 辅助工具

- **同一 `.card` 多语言对照**（`CardTranslationEditor.vue`、`ImportTranslation.vue`、`bin/card_translations.py`）：一份卡牌原稿即可维护多语种译文，切换语言一键渲染与导出。
- **更多界面语言**：在原有简中/英文基础上，新增 **繁体中文（`zh-CHT`）、日语（`ja`）、俄语（`ru`）、波兰语（`pl`）** 完整界面本地化，并附 `arkham-app/scripts/check-locales.mjs` 一致性校验脚本。
- **术语表与文本体检**（`GlossaryDialog.vue`、`bin/glossary_store.py`、`cardTextCheck.ts`）：支持自定义术语表并在编辑时辅助校验术语与标点规范。
- **AI 翻译与卡图识图导入**（`AiSettings.vue`、`AiTranslate.vue`、`CardFaceImport.vue`、`NovellaLocalizer.vue`、`bin/workspace_ai.py`、`localizer/`）：支持配置兼容 OpenAI 协议的模型进行卡牌翻译、卡图识别录入与本地化工作流。

---

## 六、全套专业导出与解耦推送能力

- **原生矢量 PDF（PNP）导出**（`bin/pdf_vector_text.py`、`bin/pdf_vector_svg.py`、`bin/pnp_exporter.py`）：
  - 文本以真实内嵌字体矢量直接写入 PDF，放大印刷与官方 PDF 同等锐利；
  - 纯 Python SVG → ReportLab 原生矢量路径转换器直接将遭遇组、扩展包 SVG 图标矢量化写入 PDF（含复杂渐变/滤镜时自动回退 1200 DPI 高分位图）。
- **分层 PSD 导出**（`bin/psd_exporter.py`）：
  - 纯 Python RGBA PSD v1 导出器，按区域（插画、卡框、文字层等）保留独立图层，便于在 Photoshop 中继续精修。
- **标准化导出（ArkhamDB / `arkham.build`）与通用多目标推送**（`StandardExportPushModal.vue`、`PushTargetProfileManager.vue`、`bin/standard_export.py`、`standard-push-service.ts`、`zipBuilder.ts`）：
  - 统一支持**单张 / 内容包（Content Pack）/ 批量多选**的离屏限流渲染与 `.zip` 导出（`pack.json` + `cards.json` + `cards/`）；
  - 自动跳过默认玩家卡背与遭遇卡背的冗余图片导出；
  - 解耦的 `PushTargetProfile` 多目标推送网关，支持 `None` / `Bearer Token` / `Custom Header` 鉴权、`json-envelope`（`arkham-homebrew-push/v1`）与 `multipart-form` 双载荷模式、自定义 `meta` 扩展字段、流式队列进度、单张重试与中途取消。
- **内容包、MOD 与 TTS 导出增强**：
  - 内容包可视化编排与排序（`PackageLayoutEditor.vue`、`PackageSortDialog.vue`、`bin/package_layout.py`）；
  - MOD 内容包导出器（`bin/mod_pack_exporter.py`）、增量导出与一致性校验（`bin/incremental_export.py`、`bin/check_export_consistency.py`）、Steam 创意工坊上传指引（`SteamUploadGuide.vue`）。

---

## 七、Docker / 云端部署、稳定性修复与自动化测试

- **容器化一键部署**：新增 `Dockerfile`、`docker-compose.yml`、`.dockerignore`、`CLOUD.md`、`bin/dev-docker.sh`，支持 Linux 本机与云端快速部署，内置健康检查与数据/工作区卷挂载。
- **关键稳定性修复**：
  - 修复双面卡加载完成后关闭图片预览再重开时，因 `ImagePreviewPanel.vue` 中 `layoutEditMode` 声明顺序触发 TDZ 异常导致预览区无法重新显示的问题。
  - 修复并发静默渲染导致底部画师与版权页脚偶发丢失的问题。
  - **多语言 AI 翻译增强与自动检测**（`bin/workspace_ai.py`、`AiSettings.vue`）：新增 `POST /api/ai/detect` 自动识别云端/本地服务商与可用模型列表；翻译前按行拆分并本地摘除行首图标（`<独特>`、`<反应>`、`<旧印>` 等）与 30 组标准加粗关键词（`【强制】↔【Forced】` 等），合并连续图标链为单占位符并兼容语序调换与未转义换行 JSON；兼容 OpenAI `o1`/`o3`/`o4`/`gpt-5*`/`gpt-6*` 的 `max_completion_tokens` 参数并透传上游错误详情。
- **自动化测试覆盖**：新增 20+ 套后端单元测试（涵盖矢量 PDF 文字与 SVG、分层 PSD、可视化排版微调、原生矢量预览、标准化导出、默认卡背跳过、双季卡框、MOD 内容包导出与工作区 AI 等模块）。
