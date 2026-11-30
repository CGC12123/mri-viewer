# MRI Viewer

基于 Vue 3、Canvas 和 FastAPI 的 NIfTI 浏览器。可以在同一病例中同步查看结构 MRI、IVIM 和灌注参数图，也可以将多种方法的结果与参考影像并排比较。

## 界面预览

### 数据集 Review

![数据集 Review 界面，显示病例筛选、六个同步影像视窗和底部切片控制](docs/images/viewer-preview.png)

### 推理数据对比

![推理数据对比界面，显示输入影像、CBV 和 CBF 对比，以及右侧对比配置](docs/images/comparison-preview.png)

截图来自实际运行的查看器。结构影像使用公开的 MNI ICBM 152 2009c 平均脑模板，病例编号、CBV／CBF 参数图和方法结果为界面演示数据。影像只用于展示界面和操作。 [McGill 模板说明与许可](https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009)

Copyright (C) 1993–2004 Louis Collins, McConnell Brain Imaging Centre, Montreal Neurological Institute, McGill University.

## 功能与操作

「数据集 Review」的六个视窗默认选择 T1W、T1c、T2W、T2FLAIR、CBV 和 CBF。各视窗可独立选择模态、IVIM 通道、色图和显示范围。

| 操作 | 使用方式 |
| --- | --- |
| 选择病例 | 左侧按分类筛选，或搜索病例编号，也可用 `[` / `]` 切换上一例 / 下一例 |
| 切换数据集 | 顶栏选择数据集。阅片页优先保留相同 `case_id`，其次选择首个病例 |
| 选择观察方向 | 顶部选择轴位、冠状位或矢状位 |
| 切换切片 | 轻滚一次切换一张，持续滚动可连续翻片。底部滑块、前后按钮和方向键也可同步切换切片 |
| 调窗宽窗位 | 在视窗内**右键拖拽**（或 `Alt + 左键拖拽`）实时调节窗宽窗位；或打开「显示设置」查看直方图、拖动双滑块、使用 `P1–P99` / `0–P99` / `Min–Max` / `±对称` 预设 |
| 色图与背景 | 支持灰度、Turbo、Viridis、Inferno、Jet 与蓝白红；非灰度色图默认开启「零值背景置黑」以去除颅外背景伪彩 |
| Mask / ROI 叠加 | 顶栏「Mask」弹窗可选择 `mask` / `wm_roi` 等掩膜模态，切换填充+轮廓、仅轮廓或仅填充，支持配色与透明度调节 |
| 放大单视窗 | 双击任意视窗（或点击右上角放大按钮）单独放大，按 `Esc` 或再次双击还原 |
| 缩放与插值 | `Ctrl / ⌘ + 滚轮` 或 `+` / `−` 缩放；底栏可切换平滑插值与锐利最近邻像素渲染 |
| 平移与十字定位 | 左键拖拽同步平移；单击设置镂空中心十字定位线；`0` 或重置按钮恢复缩放与平移 |
| 读取数值 | 视窗右上角实时显示体素数值，底栏显示当前十字定位 `(X, Y, Z)` 坐标与体素间距 |
| 浏览 IVIM | 选择 `IVIM` 后使用通道下拉框；存在 b 值元数据时显示对应 b 值 |
| 调整字号 | 从顶栏「字号」选择紧凑、标准、舒适或大号。浏览器会记住所选档位 |

「推理数据对比」分为输入影像、CBV 和 CBF 三行。横向滚动 CBV 或 CBF 时，两行联动，左侧参考影像列 `GT` 固定显示：

- **对比模式**：支持切换「原始」「残差 (`Pred − GT`)」「误差 (`|Pred − GT|`)」，快速定位模型高估/低估与误差分布。
- **统一色阶与 Colorbar**：默认开启「同行统一色阶 + 右侧统一 Colorbar」（可点击右侧色条统一调整整行上下限与色图），也支持在顶栏切换回「各自独立色阶」或「各图独立 Colorbar」。
- **闪切对比 GT**：按住顶栏「对比 GT」或键盘 `Space`，可在模型列原地瞬时切换显示 GT，松开还原。
- **方法列排序**：在「对比配置」中通过方法卡片的上下箭头调整已启用方法的展示顺序。

打开「对比配置」可选择参考数据集和输入影像、管理方法目录，并设置当前病例的对应关系。输入影像选择即时预览。方法启用、排序和病例对应在保存后读取切片。「还原」恢复到最近一次保存的配置，「保存并刷新」会保存配置并强制重新扫描方法目录与刷新切片缓存。

## 安装与启动

运行环境：Python 3.10 或更新的兼容版本；前端构建需要 Node.js 22.12 或更新的兼容版本。

在项目根目录安装 Python 依赖，并构建前端：

```bash
python -m pip install -r requirements.txt
cd frontend
npm ci
npm run build
cd ..
```

已有 `frontend/dist/` 时可以直接使用其构建产物。修改前端源码后需要重新构建。

按照下节设置 `config.json` 后启动：

```bash
bash run.sh
```

也可以直接运行：

```bash
python run.py
```

服务在前台运行，按 Ctrl+C 停止。`run.sh` 默认使用当前环境的 `python`，也支持通过 `PYTHON` 环境变量指定解释器。

### 服务配置与访问

项目提供了脱敏模板 [`config.example.json`](config.example.json)，可复制为 `config.json` 后按服务器路径修改：

```json
{
  "datasets": [
    {
      "id": "curated",
      "name": "Example dataset",
      "root": "/path/to/data/reference"
    }
  ],
  "inference_sources": [],
  "browse_roots": ["/path/to/data", "/path/to/runs"],
  "host": "127.0.0.1",
  "port": 8765,
  "auth": {
    "mode": "none",
    "allow_unauthenticated_remote": false,
    "session_ttl_hours": 168,
    "cookie_secure": false,
    "password_hash": "",
    "users": []
  }
}
```

- `browse_roots` 应仅包含存放参考数据集与推理结果的最小目录集合，避免开放整个用户主目录。
- `config.json` 与 `.run/viewer-state.json` 采用「配置为基底、运行时状态仅存增量（覆盖与隐藏列表）」的双层合并机制：新增到 `config.json` 的推理源会自动生效，在界面中删除或重命名也会持久化保留而不再与配置文件冲突；若某个目录暂时不可用，系统会降级提示而不会导致启动崩溃。

#### 登录认证与访问安全

支持三种认证模式（`auth.mode`，也可通过环境变量 `MRI_VIEWER_AUTH_MODE` 覆盖）：

- `none`：无登录模式，仅推荐在 `host` 为 `127.0.0.1`（本机或 SSH 隧道转发）时使用。若将 `host` 设为 `0.0.0.0` 且 `auth.mode` 为 `none`，服务默认拒绝启动，除非显式设置 `allow_unauthenticated_remote: true`。
- `password`：单密码模式。使用下方命令生成 `scrypt` 哈希填入 `auth.password_hash`（或临时设置环境变量 `MRI_VIEWER_PASSWORD`）。
- `users`：多用户与权限隔离模式，在 `auth.users` 中配置 `username`、`password_hash` 与 `role`（`admin` 可管理数据集/方法/目录浏览，`reviewer` 可阅片与打分，`viewer` 仅只读阅片）。

生成密码哈希：

```bash
python -m backend.auth hash-password
```

| 使用场景 | `host` | 建议 `auth.mode` | 浏览器地址 |
| --- | --- | --- | --- |
| 在服务器本机访问 | `127.0.0.1` | `none` | `http://127.0.0.1:8765/` |
| 通过 SSH 转发访问 | `127.0.0.1` | `none` | 转发建立后访问 `http://127.0.0.1:18765/` |
| 内网其他电脑直接访问 | `0.0.0.0` | `password` / `users` | `http://SERVER_IP:8765/` |

内网直接访问需要服务器允许连接对应端口。

SSH 转发在访问页面的电脑运行：

```bash
ssh -p SSH_PORT -N -L 18765:127.0.0.1:8765 USER@SERVER_IP
```

将 `SSH_PORT`、`USER` 和 `SERVER_IP` 替换为连接信息，并保持该连接运行。

默认读取项目根目录的 `config.json`，也可以指定独立配置：

```bash
MRI_VIEWER_CONFIG=config.local.json python run.py
```

配置或数据发生变化后需要重新启动服务，清除内存中的索引和影像缓存。

## 数据文件夹结构

数据集通过根目录的 `cases.json` 列出病例，通过每个病例目录的 `case.json` 指定模态文件。目录名称与病例编号可以自定义，图中使用匿名示例编号。

```mermaid
flowchart LR
    root["dataset/"] --> index["cases.json"]
    root --> gbm["glioblastoma/"]
    root --> ast["astrocytoma/"]
    root --> other["其他肿瘤类型目录/"]
    gbm --> case1["CASE_001/"]
    gbm --> case2["CASE_002/"]
    ast --> case3["CASE_003/"]
    case1 --> meta["case.json"]
    case1 --> structural["T1W.nii.gz · T1c.nii.gz<br/>T2W.nii.gz · T2FLAIR.nii.gz"]
    case1 --> ivim["IVIM.nii.gz"]
    case1 --> perfusion["CBV.nii.gz · CBF.nii.gz"]
    case1 --> masks["mask.nii.gz 等可选图像"]
```

| 位置示例 | 内容与要求 |
| --- | --- |
| `dataset/cases.json` | 必需，列出病例编号、分类及相对数据集根目录的病例路径 |
| `dataset/glioblastoma/CASE_001/case.json` | 必需，提供 `files` 映射及可选的 IVIM b 值 |
| `dataset/glioblastoma/CASE_001/T2W.nii.gz` | 必需的三维空间参考图像 |
| 同一病例下的其他 NIfTI | 按实际拥有的模态提供，并在 `files` 中登记 |

### 根目录索引：`cases.json`

```json
{
  "cases": [
    {
      "case_id": "CASE_001",
      "category": "glioblastoma",
      "path": "glioblastoma/CASE_001"
    },
    {
      "case_id": "CASE_002",
      "category": "glioblastoma",
      "path": "glioblastoma/CASE_002"
    },
    {
      "case_id": "CASE_003",
      "category": "astrocytoma",
      "path": "astrocytoma/CASE_003"
    }
  ]
}
```

- `case_id`：页面显示和搜索使用的病例编号；跨数据集比较同一病例时应保持一致。
- `category`：界面中用于筛选病例的分类名称。
- `path`：相对数据集根目录的路径，不允许绝对路径、`..` 或重复病例路径。

仅创建病例文件夹不会使其自动出现在列表中，需要将病例登记到 `cases.json`。当前服务不读取 `dataset.json`、训练划分或 SHA256 字段。

### 病例元数据：`case.json`

```json
{
  "files": {
    "T1W": { "path": "T1W.nii.gz" },
    "T1c": { "path": "T1c.nii.gz" },
    "T2W": { "path": "T2W.nii.gz" },
    "T2FLAIR": { "path": "T2FLAIR.nii.gz" },
    "IVIM": { "path": "IVIM.nii.gz" },
    "CBV": { "path": "CBV.nii.gz" },
    "CBF": { "path": "CBF.nii.gz" },
    "mask": { "path": "mask.nii.gz" }
  },
  "bvalues_s_per_mm2": [0, 50, 100, 200, 400, 800, 1000]
}
```

此处的 b 值用于说明文件格式，对应一个第四维长度为 7 的 IVIM 文件。实际使用时填写真实 b 值，并保持列表长度、顺序与 IVIM 第四维完全一致。未提供 b 值列表时，页面按照通道编号显示。

`files` 的键名用于模态下拉框，`path` 相对当前病例目录，也可以指向病例目录内部的子目录。支持 `.nii` 和 `.nii.gz`，结构像与参数图通常为三维，IVIM 为四维。额外的三维或四维图像也可以通过 `files` 登记。

文件名可以自定义；使用 `<modality>.nii.gz` 便于统一管理。文件路径必须位于当前病例目录内部。

### 缺失模态与空间要求

- 当前版本要求每个病例提供 `T2W`，其空间网格作为同步浏览的参考。
- 其他模态可以缺失，此时从 `files` 中省略对应记录，下拉框不会显示该模态。视窗原来选择的模态不可用时，会选择该病例列表中的第一个模态。
- `files` 已登记的文件必须实际存在且能够被 NiBabel 读取；文件缺失或损坏会导致病例加载报错。
- 同步显示要求各模态前三维的 shape 和 affine 与 T2W 一致。网格不一致时，对应视窗显示错误。需要在使用 viewer 之前完成配准与重采样。

### 推理结果目录

每种方法使用一个根目录。查看器扫描根目录下的两级子目录 `<分类>/<病例编号>/`，识别其中的 `syn_CBV.nii.gz` 和 `syn_CBF.nii.gz`。病例编号唯一匹配时可以自动建立对应关系，也可以在方法卡片中手动选择。推理图像的 shape 和 affine 须与对应参考病例的 T2W 一致。

## 空间与数值显示

NiBabel 根据 NIfTI affine 将数组排列为 RAS 方向，仅调整轴顺序并翻转，不进行插值。显示比例采用实际体素间距。

采用神经学显示约定：轴位与冠状位左侧为 L、右侧为 R；矢状位左侧为 P、右侧为 A。

每个三维体积或 IVIM 通道默认使用有限非零数值的 P1–P99 作为显示范围。修改上下限和色图仅改变屏幕显示；数值读数保留原值，负值不会被置零。

原始影像与病例元数据以只读方式访问。推理对比配置保存在 `.run/viewer-state.json`。

## 开发与验证

Python 提供 API 和 `frontend/dist/` 静态页面。前端开发时，在一个终端运行 Python 服务，在另一个终端运行：

```bash
cd frontend
npm run dev
```

使用终端提示的开发地址访问页面。Vite 将 `/api` 请求代理到 `http://127.0.0.1:8765`；修改后端端口时需要同步调整 `frontend/vite.config.js` 中的代理地址。

现有真实数据测试：

```bash
python -B -m unittest backend.test_real_data
```

该测试用于当前项目的 `curated`、`processed` 两个数据集，要求各自首个病例具有默认六个模态和 IVIM。它核对切片数值、三个观察方向、IVIM 通道和非法请求处理，并确认根目录索引未改变。换用其他数据集时，需要根据实际配置调整测试的数据前提。
