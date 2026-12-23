# 校园成绩分析看板

一个 Streamlit Web 应用：上传成绩表（CSV / Excel），自动清洗与识别列，支持筛选、统计、图表、自动结论与导出。

## 功能

- 上传 CSV / Excel，或使用内置示例数据（180 名学生、2,160 条成绩记录）
- 自动识别 学号 / 姓名 / 专业 / 班级 / 学期 / 课程 / 成绩
- 支持宽表（多列课程成绩自动展开成长表）
- 自动清洗：缺失成绩、超出 0–100、完全重复
- 筛选：专业、班级、课程、学期
- 5 个 KPI：学生数、平均分、及格率、优秀率（≥85）、课程数
- 自动结论：最强/最弱专业、及格率最低课程、整体通过情况
- 可视化：
  - 各课程平均分
  - 各专业平均分
  - 成绩分布直方图
  - 各专业箱线图
  - 各班级平均分
  - 各课程及格率
  - 专业 × 课程热力图
  - 学期趋势（多学期时）
  - 平均分 Top 10 学生
- 导出：学生排名 CSV、清洗后明细 CSV、四表汇总 Excel

## 本地运行

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

打开浏览器 `http://localhost:8501`。

## 部署到 Streamlit Community Cloud

1. 在 GitHub 新建 Public 仓库（例如 `grade-dashboard`）
2. 上传本目录文件：`streamlit_app.py`、`requirements.txt`、`README.md`、`.streamlit/`、`samples/`
3. 打开 https://share.streamlit.io → New app
   - Repository：你的账号 / `grade-dashboard`
   - Branch：`main`
   - Main file path：`streamlit_app.py`
4. Deploy，等待构建完成，得到 `https://xxx.streamlit.app` 域名
5. 把域名提交到作业即可

> 示例数据很小（约 200 KB），不会给云部署带来负担。
