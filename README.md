# PitchLab · 基于 MobileNetV3 的足球球队分类优化与系统实现

PitchLab 是独立运行的足球视频分析实训项目。它把球员上半身图像分为同场 A、B 两队，在网页中展示跟踪框、对照实验、误判样本和历史回放统计。源码与运行数据均放在项目目录内，无需引用其他足球工程。

## 立即体验

已构建的 Windows 本机可双击 **Start.cmd**，或打开 [本机网页](http://127.0.0.1:8765/) 和 [接口文档](http://127.0.0.1:8765/docs)。

- **视频分析**　播放 30 秒历史片段，切换本场 HSV、改进 MobileNetV3 或隐藏标记。点击示例或上传单人上半身裁剪图进行本机推理。
- **模型对比**　查看 6 种方法的准确率、Macro-F1、召回率和单张推理耗时，按场景筛选，复核混淆矩阵和误判样本。
- **数据回放**　查看历史数据集的批处理、爬虫辅助目录和 Kafka 回放的 10 秒窗口统计。

## 三路数据

| 通道 | 来源与用途 | 本机实测 |
|---|---|---:|
| 下载的历史数据集 | Kaggle TeamTrack 足球侧视视频和标注，经 HDFS 与 Spark 生成模型样本索引 | 8 段视频、8 份标注、13,164 条观测 |
| 爬虫辅助数据 | Python 抓取 TeamTrack 官方项目页的采集目录，记录摄像设备、分辨率、时长与框数，用于核对本地取样范围 | 6 条目录记录，经 HDFS 归档和 MySQL 查询 |
| 实时流 | 将测试集分类结果作为历史事件重放，Kafka 接收，Spark Structured Streaming 按事件时间分窗并写入 MySQL | 3,299 条事件、12 条分队窗口记录 |

辅助目录的规模是发布方给出的全集统计。模型训练和三个数据划分使用本地裁剪样本。 [TeamTrack 官方项目页](https://atomscott.github.io/TeamTrack/)

## 一主两从部署

所有节点运行在同一台 Windows 主机的 Docker Desktop 中。HDFS 由 1 个 NameNode 和 2 个 DataNode 组成，两个 DataNode 各有独立数据卷，新文件默认存放 2 份副本。Spark 由 1 个 Master 和 2 个 Worker 组成，批处理和历史回放流任务提交到该集群。

查看 [HDFS 节点页面](http://127.0.0.1:19870/dfshealth.html#tab-datanode) 和 [Spark Master 页面](http://127.0.0.1:18080/)。验收命令见 [部署与答辩手册](docs/部署与答辩.md)。

## 本次实验

选用 [Kaggle TeamTrack](https://www.kaggle.com/datasets/atomscott/teamtrack) 足球侧视子集中的 8 个片段。共 13,164 张有效上半身图，训练 6,575 张、验证 3,290 张、测试 3,299 张。使用官方目录内的不同片段，保留门将。

| 方法 | 准确率 | Macro-F1 | 错分 |
|---|---:|---:|---:|
| 原配色 HSV 单帧投票，仅作迁移参照 | 68.87% | 0.6751 | 1027 |
| 适配本场的 HSV 规则 | 85.63% | 0.8534 | 474 |
| HSV + 逻辑回归 | 96.76% | 0.9676 | 107 |
| MobileNetV3-Small | 97.76% | 0.9776 | 74 |
| MobileNetV3-Small + 数据增强 | 98.30% | 0.9830 | 56 |
| 数据增强 + 空间加权池化 | **98.58%** | **0.9858** | **47** |

改进网络增加 576 个可训练参数。与原版网络相比少错 27 张。测试反映同场、同机位的标注框分类效果。跨比赛换球衣后需重新校准或训练，视频的自动检测和跟踪还会引入额外误差。

## 从源码构建

建议使用 Windows、Python 3.12、Node.js 和 Docker Desktop。初次运行需联网。公开仓库不提供原始视频、权重、依赖缓存和密码。在项目根目录的 PowerShell 中执行以下命令。

    .\Setup.ps1
    .\Build.ps1 -VerifyReplay
    .\Start.cmd

若只做本地模型和网页演示，可将第二步改为 .\Build.ps1 -LocalOnly。已有数据与权重时，用 .\Build.ps1 -ReuseData -ReuseTraining -VerifyReplay 重新验收大数据链路。详见 [部署与答辩手册](docs/部署与答辩.md)。

## 工程组成

| 目录 | 功能 |
|---|---|
| crawler | Kaggle ZIP64 分段下载、校验、标注解析、抽帧和裁剪 |
| model | HSV 投票、逻辑回归、MobileNetV3 训练、加权池化、场景实验与 YOLOv8n + ByteTrack 视频推理 |
| spark、producer、sql | HDFS、Spark SQL、Kafka 历史回放、Structured Streaming 和 MySQL |
| backend、frontend | FastAPI、Vue 3、ECharts，前端依赖从本机加载 |
| tests、scripts | 自动化测试、环境初始化、依赖校验与启动 |
| data | 本地生成的原始数据、样本、权重、日志及截图，Git 忽略 |

## 项目材料

[120 课时课程大纲](docs/课程大纲.md) · [实验报告](docs/实验报告.md) · [完整指标](docs/metrics.json) · [部署、数据字典与答辩提纲](docs/部署与答辩.md) · [验收记录](docs/验收记录.md)

课程建议分工及尚需教师确认的事项见手册。项目使用独立 Docker Compose，本机已验证 HDFS、Spark、Kafka、MySQL 和 Web 端。教师指定离线包未随项目提供。
