<!-- markdownlint-disable MD033 -->
# 宁宝工具集 V4

[![Python](https://img.shields.io/badge/Python-3.13.13-blue?logo=python)](https://www.python.org/downloads/release/python-31313/)
[![License](https://img.shields.io/badge/License-Apache%202.0-red?logo=apache)](Core/LICENSE.txt)
[![Platform](https://img.shields.io/badge/Platform-Windows%2011-0078D4?logo=windows)](https://www.microsoft.com/zh-hk/software-download/windows11)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/the-shop/mitnc/blob/main/LICENSE)
> 宁幻雪 个人自用 Python 工具集合 —— 本地运行 · 免联网 · 零数据收集 · 隐私安全

## 项目简介

宁宝工具集是一款桌面工具箱应用，采用**主程序 + 分类子工具**的模块化架构。主启动器统一管理 10 大工具分类、六七十个子工具（另含归档版本与报废淘汰归档），所有功能均在本地完成，不收集、不上传任何用户数据。

**核心特性：**

- 免注册、免登录、免授权、无广告
- 全部功能离线可用，数据完全本地处理
- 不收集、不上传任何用户数据
- 模块化设计，按需启动子工具，互不干扰
- 支持开发模式（Python 脚本）与打包模式（EXE）双运行方式
- 内置授权验证机制（开源项目自带授权文件，无需破解）
- 注意本项目能用，但不好用
- 带P是测试过的，基本上没问题

## 工具一览

|分类|工具|进度|
|------|------|------|
|**PDF 工具**|PDF 拆分(已测试) · PDF 合并 · PDF 压缩 · PDF 转 Word · PDF 加水印 · PDF 转图片 · 图片转 PDF · PDF 合并为单页 · PDF 删除页面 · PDF 旋转 · PDF 反转页面 · OCR PDF · PDF 目录 · PDF 元数据 · PDF 自动改文件名 · PDF 损坏检测|更新中|
|**图片工具**|九宫格分割 · 格式转换 · ICO 转换 · 图片合成 · 批量裁剪|更新中|
|**音频工具**|视频音频提取|更新中|
|**文件工具**|目录树生成器 · 文件时间修改器 · 空文件夹清理|更新中|
|**其他工具**|数字小写转大写 · 长度单位换算 · 英文大小写转换 · 字符频率分析器 · 内存压缩管理 · VX 群聊消息发送|更新中|
|**B 站工具**|封面与表情包图片批量压缩 · 带货链接分批处理 · 商品链接 ID 提取|更新中|
|**计算器工具**|数学和统计 · 分数 · 代数 · 三角函数 · 二进制 · 体积 · 表面积 · 圆周率· 多边形周长计算器 · 多边形面积计算器|更新中|
|**小游戏**|24 点 · 数独 · 猜数字 · 2048 · 凹凸拼图|更新中|
|**下载工具**|HuggingFace 模型下载 · ModelScope 模型下载 · 图片下载|更新中|
|**生活辅助工具**|路线换乘工具|更新中|
|**归档版本**|PDF 拆分（V3 旧版） · PDF合并（V3 旧版）|保留归档|
|**废弃版本**|面积计算器 · 周长计算器|停止维护|

## 项目结构

```text
snow-toolbox/
├── San yuan Gong Ju_V4.py   # 主启动器（Flet GUI）
├── Core/                     # 核心资源（授权、字体许可等）
├── Image/                    # 图标与字体资源
│   ├── icon.ico              # 应用图标
│   ├── icon.png              # 应用图标（PNG）
│   └── AlibabaPuHuiTi-3-55-RegularL3.ttf  # 内置字体
├── PDF tool-V3/              # PDF 工具集
├── Picture tool-V3/          # 图片工具集
├── Audio tool-V3/            # 音频工具集
├── File tool-V3/             # 文件工具集
├── Other tool-V3/            # 其他工具集
├── Station B tool-V3/        # B 站专用工具集
├── Calculator tool-V3/       # 计算器工具集
├── Mini-games-V3/            # 小游戏集
├── Download tool-V3/         # 下载工具集
├── Life Assistance-V3/       # 生活辅助工具集
├── Archive version-V0/       # 归档版本
└── scrap-V0/                 # 报废淘汰工具集(不在维护更新，有更好的替换)
```

**运行架构：**

主启动器启动后，通过 Tab 页分类展示所有工具。点击工具按钮时，以独立子进程方式启动对应的 Python 脚本，实现工具间的隔离运行。

## 环境要求

- **Python** 3.10+（开发环境 3.13.13）
- **操作系统** Windows 11（开发测试平台）
- **FFmpeg** 音频工具必需，Windows 下安装：`winget install ffmpeg`

## 安装依赖

在项目根目录使用项目虚拟环境安装依赖：

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```


## 更新日志(概况)

|版本|日期|内容|详细|
|------|------|------|------|
|V4.3.13+tools100|2026-12-20|1.PDF拆分速度提升 1.1–1.7 倍；实际提升取决于 PDF 页数、存储速度和 CPU|无|
|V4.3.12+tools70|2026-09-26|1.新增视频模块子工具<br>2.调整优化部分功能|
|V4.2.11+tools63|2026-09-24|1.调整优化部分子工具界面<br>2.新增一些子工具|无|
|V4.2.10+tools53|2026-09-13|1.新增大量PDF系列工具<br>2.调整打包方式(项目依然是开源状态)|无|
|V4.2.9+tools45|2026-09-03|1.图片下载工具新增txt格式文件导入功能<br>2.新增图片批量裁剪工具<br>3.新增图片对比重命名工具|无|
|V4.2.8+tools43|2026-08-31|1.新增路线换乘工具(本工具只提供功能，不提供数据)<br>2.优化部分工具的界面|无|
|V4.2.7+tools42|2026-08-30|1.新增遗留版本分支(旧版本的性能要优于新版本，妥妥的反向优化了，但不管新版本更新，但旧版本保留)<br>2.优化了pdf拆分的界面优化|无|
|V4.2.6+tools42|2026-08-27|1.新增PDF压缩工具<br>2.优化PDF系列工具运行效率<br>3.+新增版本号后缀，tools42表示本发行包内含42个可用工具|无|

> V1 ~ V4.2.5 的历史日志见 [项目更新日志.md](项目更新日志.md)

## 许可协议

**作者**：宁幻雪  
**协议**：Apache License 2.0 与 MIT + NO CLAUDE License (MITNC-1.0)，本项目同时遵守这两个开源协议  
**联系**：[Bilibili 主页](https://space.bilibili.com/556216088)  
**授权宣传** ：[Bilibili 主页](https://space.bilibili.com/3546580200196227)

```text
Copyright [2025-2026] [宁幻雪]

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```

附加协议：LicenseRef-MITNC-1.0

## 免责声明

1. 隐私与数据收集声明（不包含相关依赖）
本项目在运行、安装或使用过程中，不会向项目作者、维护者或任何第三方服务器发送、上传或收集您的任何个人信息、设备数据或使用记录。所有数据的存储与处理均仅在您的本地环境中进行，请用户自行做好本地数据的安全备份与防护。
2. 使用风险承担
用户在使用、修改、分发本项目时，需自行承担全部风险。因使用或无法使用本项目导致的任何直接、间接、附带、特殊、惩戒性或后果性损害（包括但不限于数据丢失、业务中断、利润损失或计算机系统故障），项目维护者及贡献者概不负责，即使已被告知发生此类损害的可能性。
3. 代码与内容准确性
尽管我们尽力确保代码质量与文档准确性，但本项目不保证：
代码完全无错误、无漏洞或无安全缺陷；
文档内容绝对准确、完整或及时更新；
项目功能满足用户的所有特定需求。
4. 第三方依赖与链接
本项目可能包含第三方库、插件或外部链接。这些资源由各自所有者维护，其可用性、安全性及合规性不在本项目的控制范围内。用户需自行评估并遵守第三方资源的相关条款。
5. 技术支持与更新
本项目为开源项目，不提供任何形式的官方技术支持、保修服务或强制性更新承诺。维护者有权根据社区反馈、个人意愿或资源情况，随时暂停、修改或终止项目的开发与维护。
6. 法律合规与责任限制
用户在使用本项目时，需遵守所在国家/地区的法律法规。若因用户违反法律法规或滥用本项目导致的任何法律责任，由用户自行承担
7. 条款修改与解释权
本免责声明可能随项目发展进行更新，修改后的条款将在项目仓库中公布，自公布之日起生效。用户继续使用本项目即视为接受更新后的条款。本条款的最终解释权归项目维护团队所有

```bash
git status
git add .
git commit -m "V4版本更新"
git push origin main
```

## 使用开源项目

## 测试报告