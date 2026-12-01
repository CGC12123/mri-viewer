<div align="center">

# MRI Viewer

**基于 Vue 3、HTML5 Canvas 与 FastAPI 的 NIfTI 多模态阅片与模型推理对比工作台**

[English](README.md) | 简体中文

![Vue 3](https://img.shields.io/badge/Vue-3.5-42b883?style=flat-square&logo=vue.js&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.136-009688?style=flat-square&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)
![NiBabel](https://img.shields.io/badge/NIfTI-NiBabel%205.3-0ea5e9?style=flat-square)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue?style=flat-square)](LICENSE)

</div>

在同一病例中同步浏览结构 MRI、多 b 值 IVIM 与灌注参数图（CBV / CBF），并将多种模型的推理结果与参考真值（GT）在统一尺度下并排对比。

---

## 界面预览

| 数据集 Review | 推理数据对比（统一色条） | 残差图与 Mask 叠加 |
| :---: | :---: | :---: |
| [<img src="docs/images/viewer-preview.png" alt="数据集 Review 界面，显示病例筛选、六个同步影像视窗和底部切片控制" width="100%" />](docs/images/viewer-preview.png) | [<img src="docs/images/comparison-preview.png" alt="推理数据对比界面，显示输入影像、CBV 和 CBF 对比及同行统一色条" width="100%" />](docs/images/comparison-preview.png) | [<img src="docs/images/error-mask-preview.png" alt="残差误差图与 Mask 叠加界面，显示 Pred - GT 对称残差分布与病灶 ROI 轮廓填充" width="100%" />](docs/images/error-mask-preview.png) |

> 预览使用公开的 MNI ICBM 152 2009c 平均脑模板，病例编号、ROI 掩膜、CBV／CBF 参数图与模型结果为界面演示数据。[McGill 模板说明与许可](https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009) · Copyright (C) 1993–2004 Louis Collins, McConnell Brain Imaging Centre, Montreal Neurological Institute, McGill University.

---

## 核心特性

- **同步多模态三视图**：轴位 / 冠状位 / 矢状位自动 RAS 对齐与真实体素间距显示，滚轮翻片、同步平移缩放、中心镂空十字定位。
- **专业窗宽窗位（W/L）与科学色图**：右键拖拽实时调窗、48-bin 直方图与双滑块预设；支持灰度、`Jet`、`Turbo`、`Viridis`、`Inferno` 与蓝白红，非灰度图默认零值置黑。
- **推理对比与误差分析**：多模型并排对比与列排序、**残差（`Pred − GT`）** / **绝对误差（`|Pred − GT|`）**、**同行统一色阶与共享 Colorbar**（保留独立色阶/色条可选），按住 `Space` 闪切对比 GT。
- **Mask / ROI 叠加**：支持单标签与多标签掩膜以「填充+轮廓 / 仅轮廓 / 仅填充」叠加至全部视窗。
- **高性能缓存与安全认证**：前后端切片缓存及相邻层预取；可配置 `none` / `password` / `users` 登录认证与角色权限控制。

---

## 快速开始

环境要求：**Python 3.10+**，构建前端需要 **Node.js 22.12+**。

```bash
# 1. 安装 Python 依赖
python -m pip install -r requirements.txt

# 2. 构建前端静态产物
cd frontend && npm ci && npm run build && cd ..

# 3. 复制配置模板并填入服务器数据路径
cp config.example.json config.json

# 4. 启动服务（前台运行，Ctrl+C 停止）
bash run.sh
```

默认监听 `http://127.0.0.1:8765/`；若需局域网直连或开启密码/多用户登录，请参阅配置文档。

---

## 详细文档

| 文档 | 内容说明 |
| --- | --- |
| [配置、认证与远程访问](docs/configuration.md) | `config.json` 全字段说明、`browse_roots` 安全范围、密码哈希生成与 `users` 角色权限、SSH 转发与环境变量 |
| [数据目录结构与显示约定](docs/data-format.md) | `cases.json` / `case.json` 格式、IVIM b 值、推理结果目录结构、RAS 方向与神经学显示约定 |
| [功能操作与开发验证](docs/usage-and-dev.md) | 完整快捷键与交互说明、推理对比配置流程、Vite 开发联调与后端单元测试命令 |

---

## 开源协议

本项目基于 [GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE) 开源。
