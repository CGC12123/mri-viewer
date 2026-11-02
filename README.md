# MRI Viewer

基于 Vue 3、Canvas 和 FastAPI 的只读 NIfTI 浏览器，用于在同一病例中同步查看结构 MRI、IVIM 和 CBV/CBF 等图像。

![MRI Viewer 界面示意图](docs/images/viewer-preview.png)

上图基于实际页面经 AI 编辑制作，病例姓名和检查编号已遮盖，数据集名称已替换。影像仅用于展示界面布局，不用于数值分析或诊断。

## 功能与操作

六个视窗默认显示 T1W、T1c、T2W、T2FLAIR、CBV 和 CBF，各视窗可以独立选择模态、IVIM 通道、色图和显示范围。

| 操作 | 使用方式 |
| --- | --- |
| 选择病例 | 左侧按肿瘤类型分组，搜索框匹配病例编号 |
| 切换数据集 | 顶部选择数据集；优先保留相同 `case_id`，否则选择首个病例 |
| 选择观察方向 | 顶部选择轴位、冠状位或矢状位 |
| 切换切片 | 滚轮、底部滑块、左右按钮或方向键，六个视窗同步更新 |
| 缩放 | Ctrl／Command 加滚轮，或键盘 `+`、`-` |
| 平移 | 拖动影像，六个视窗同步移动 |
| 十字定位 | 单击影像设置位置，顶部按钮控制定位线显示 |
| 重置视图 | 顶部重置按钮或键盘 `0`，恢复缩放和平移 |
| 读取数值 | 视窗右上角显示鼠标或定位位置对应的原始体素数值 |
| 设置显示 | 视窗设置按钮选择灰度、Jet 或蓝白红色图，输入显示上下限 |
| 浏览 IVIM | 选择 `IVIM` 后使用通道下拉框；存在 b 值元数据时显示对应 b 值 |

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

`config.json` 示例：

```json
{
  "datasets": [
    {
      "id": "curated",
      "name": "Example dataset",
      "root": "/path/to/dataset"
    }
  ],
  "host": "127.0.0.1",
  "port": 8765
}
```

`root` 指向包含 `cases.json` 的数据集根目录。每个数据集使用唯一的 `id`；当前页面默认请求 `curated`，因此配置中需要保留一个 `id` 为 `curated` 的数据集。可以继续添加其他数据集，`name` 用于页面显示。

| 使用场景 | `host` | 浏览器地址 |
| --- | --- | --- |
| 在服务器本机访问 | `127.0.0.1` | `http://127.0.0.1:8765/` |
| 内网其他电脑直接访问 | `0.0.0.0` | `http://SERVER_IP:8765/` |
| 通过 SSH 转发访问 | `127.0.0.1` | 转发建立后访问 `http://127.0.0.1:18765/` |

内网直接访问需要服务器允许连接对应端口。当前服务没有登录认证，能够连接服务的用户可以读取配置中的病例列表与影像，应在受控网络中使用。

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
- `category`：页面中的病例分组名称。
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

## 空间与数值显示

NiBabel 根据 NIfTI affine 将数组排列为 RAS 方向，仅调整轴顺序并翻转，不进行插值。显示比例采用实际体素间距。

采用神经学显示约定：轴位与冠状位左侧为 L、右侧为 R；矢状位左侧为 P、右侧为 A。

每个三维体积或 IVIM 通道默认使用有限非零数值的 P1–P99 作为显示范围。修改上下限和色图仅改变屏幕显示；数值读数保留原值，负值不会被置零。

服务只读取数据与元数据，不执行 DICOM 转换、配准、灌注计算、归一化或文件写回。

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
