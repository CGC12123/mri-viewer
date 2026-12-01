[← 返回主页](../README_ZH.md) · 简体中文 | [English](data-format_en.md)

# 数据目录结构与显示约定

## 数据文件夹结构

数据集通过根目录的 `cases.json` 列出病例，通过每个病例目录的 `case.json` 指定模态文件。目录名称与病例编号可以自定义，以下使用匿名示例编号。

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
| `dataset/glioblastoma/CASE_001/T2W.nii.gz` | 推荐作为三维空间参考图像（缺失时按 `T1W` / `T1c` / `T2FLAIR` / 首模态顺延） |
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

- `files` 键名用于模态下拉框，`path` 相对当前病例目录，支持 `.nii` 和 `.nii.gz`（三维体积或四维 IVIM）。
- `bvalues_s_per_mm2` 长度与顺序应与 IVIM 第四维完全一致；未提供时按通道编号显示。
- 同步显示要求同一病例各模态前三维的 `shape` 和 `affine` 与参考模态一致（容差 `1e-4`），须在使用前完成配准与重采样。

### 推理结果目录

每种方法使用一个根目录。查看器扫描根目录下的两级子目录 `<分类>/<病例编号>/`，识别其中的 `syn_CBV.nii.gz` 和 `syn_CBF.nii.gz`。病例编号唯一匹配时自动建立对应关系，也可在方法卡片中手动指定。

---

## 空间与数值显示约定

- **RAS 规范化**：NiBabel 根据 NIfTI `affine` 将数组排列为 RAS 方向，仅调整轴顺序并翻转，不进行插值；画布显示比例采用实际体素间距。
- **神经学显示约定（Neurological convention）**：轴位与冠状位左侧为 `L`、右侧为 `R`；矢状位左侧为 `P`、右侧为 `A`。
- **默认窗宽窗位**：每个三维体积或 IVIM 通道默认使用有限非零数值的 `P1–P99` 作为显示范围。调整上下限或色图仅影响屏幕显示，右上角体素读数始终保留原始数值（负值不会被置零）。
- **只读数据**：所有原始 NIfTI 影像与 `cases.json` / `case.json` 均以只读方式访问。
