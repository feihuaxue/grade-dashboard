"""校园成绩分析看板 · Streamlit 版。

上传成绩表（或使用示例数据）→ 自动清洗与识别列 → 多维筛选 → 图表与结论。
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

BASE = Path(__file__).resolve().parent
SAMPLE = BASE / "samples" / "成绩示例.csv"

st.set_page_config(
    page_title="校园成绩分析看板",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

CSS = """
<style>
.block-container { max-width: 1220px; padding-top: 2.0rem; }
.hero { background: linear-gradient(135deg, #0f172a 0%, #1d4ed8 100%);
        color: #fff; border-radius: 18px; padding: 20px 26px; margin-bottom: 16px; }
.hero h1 { font-size: 28px; margin: 0 0 6px; color: #fff; }
.hero p { color: #cbd5e1; margin: 0; font-size: 14px; }
.insight { background: #f8faff; border: 1px solid #dbe6fb; border-left: 4px solid #2563eb;
           border-radius: 12px; padding: 14px 18px; margin: 12px 0; }
.insight h4 { margin: 0 0 8px; color: #2563eb; font-size: 14px; }
.insight li { margin: 4px 0; line-height: 1.7; color: #334155; }
.quality { background: #fffbeb; border: 1px solid #fde68a; color: #92400e;
           border-radius: 10px; padding: 10px 14px; font-size: 13px; }
.kpi-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin: 8px 0 6px; }
.kpi { background: #fff; border: 1px solid #e6eaf2; border-radius: 12px; padding: 12px 14px; }
.kpi .label { color: #6b7280; font-size: 12px; }
.kpi .value { color: #0f172a; font-size: 22px; font-weight: 700; margin: 2px 0; white-space: nowrap; }
.kpi .hint { color: #98a2b3; font-size: 11px; }
@media (max-width: 800px) { .kpi-grid { grid-template-columns: repeat(2, 1fr); } }
</style>
"""


def clean_col(name) -> str:
    return " ".join(str(name).replace("\n", " ").replace("\u3000", " ").split())


def read_raw(data: bytes) -> tuple[pd.DataFrame, str]:
    """按文件内容读取 CSV / Excel；返回 (原始表, 读取说明)。"""
    if data[:4] == b"PK\x03\x04":
        return pd.read_excel(io.BytesIO(data), sheet_name=0, engine="openpyxl"), "xlsx"
    if data[:4] == b"\xd0\xcf\x11\xe0":
        return pd.read_excel(io.BytesIO(data), sheet_name=0, engine="xlrd"), "xls"
    text = None
    encoding = ""
    for candidate in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            text = data.decode(candidate)
            encoding = candidate
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = data.decode("utf-8", errors="replace")
        encoding = "utf-8(有乱码)"
    for sep in (",", "\t", ";", "|"):
        try:
            frame = pd.read_csv(io.StringIO(text), sep=sep)
            if len(frame.columns) >= 2:
                return frame, f"csv({encoding}, 分隔符 {repr(sep)})"
        except Exception:  # noqa: BLE001
            continue
    raise ValueError("没有读出表格。请确认是 CSV / Excel，第一行是表头。")


ALIASES = {
    "学号": ("学号", "学生号", "学生编号", "学生id", "student_id", "id", "编号", "考号"),
    "姓名": ("姓名", "名字", "学生姓名", "name"),
    "专业": ("专业", "专业名称", "院系", "学院", "major"),
    "班级": ("班级", "班", "行政班", "class"),
    "学期": ("学期", "学年", "学年学期", "semester", "term"),
    "课程": ("课程", "课程名称", "科目", "subject", "course"),
    "成绩": ("总评成绩", "综合成绩", "总评", "成绩", "分数", "得分", "score", "grade", "mark"),
}


def pick(cols: list[str], aliases: tuple[str, ...]) -> str | None:
    lower = {c.lower(): c for c in cols}
    for alias in aliases:
        if alias.lower() in lower:
            return lower[alias.lower()]
    for c in cols:
        if any(alias.lower() in c.lower() for alias in aliases):
            return c
    return None


def normalize(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """把任意成绩表整理成 学号/姓名/专业/班级/学期/课程/成绩 长表。"""
    frame = raw.copy()
    frame.columns = [clean_col(c) for c in frame.columns]
    cols = list(frame.columns)
    info = {"raw_rows": len(frame), "raw_cols": len(cols), "notes": []}

    # 宽表：没有单列“成绩”，但多列 0-100 数值 → melt
    score_col = pick(cols, ALIASES["成绩"])
    if score_col is None:
        meta_cols = []
        for key in ("学号", "姓名", "专业", "班级", "学期"):
            found = pick(cols, ALIASES[key])
            if found:
                meta_cols.append(found)
        wide_scores = []
        for c in cols:
            if c in meta_cols:
                continue
            numeric = pd.to_numeric(frame[c], errors="coerce")
            if numeric.notna().mean() >= 0.7 and numeric.dropna().between(0, 100).mean() >= 0.9:
                wide_scores.append((c, numeric))
        if wide_scores:
            base = frame[[c for c in meta_cols if c in frame.columns]].copy()
            pieces = []
            for c, numeric in wide_scores:
                part = base.copy()
                part["课程"] = c
                part["成绩"] = numeric
                pieces.append(part)
            frame = pd.concat(pieces, ignore_index=True)
            info["notes"].append(f"检测到宽表，已把 {len(wide_scores)} 个成绩列展开成长表")
            cols = list(frame.columns)
            score_col = "成绩"

    id_col = pick(cols, ALIASES["学号"])
    name_col = pick(cols, ALIASES["姓名"])
    major_col = pick(cols, ALIASES["专业"])
    class_col = pick(cols, ALIASES["班级"])
    term_col = pick(cols, ALIASES["学期"])
    course_col = pick(cols, ALIASES["课程"])
    score_col = pick(cols, ALIASES["成绩"]) or score_col

    if score_col is None:
        raise ValueError("没有找到成绩列。请让表头包含“成绩/分数/总评成绩”之一。")

    result = pd.DataFrame()
    result["学号"] = frame[id_col].astype(str).str.strip() if id_col else [str(i + 1) for i in range(len(frame))]
    result["姓名"] = frame[name_col].astype(str).str.strip() if name_col else result["学号"]
    result["专业"] = frame[major_col].astype(str).str.strip() if major_col else "未填写"
    result["班级"] = frame[class_col].astype(str).str.strip() if class_col else "未填写"
    result["学期"] = frame[term_col].astype(str).str.strip() if term_col else "未填写"
    result["课程"] = frame[course_col].astype(str).str.strip() if course_col else "未填写"
    result["成绩"] = pd.to_numeric(frame[score_col], errors="coerce")

    info["no_id"] = id_col is None
    info["no_name"] = name_col is None
    info["no_major"] = major_col is None
    info["no_class"] = class_col is None
    info["no_term"] = term_col is None
    info["no_course"] = course_col is None

    # 清洗
    info["missing_score"] = int(result["成绩"].isna().sum())
    bad = result["成绩"].notna() & ~result["成绩"].between(0, 100)
    info["invalid_score"] = int(bad.sum())
    result = result[result["成绩"].between(0, 100)].copy()
    before = len(result)
    result = result.drop_duplicates()
    info["duplicates"] = before - len(result)
    result["成绩"] = result["成绩"].round(1)
    result["是否及格"] = result["成绩"] >= 60
    result["是否优秀"] = result["成绩"] >= 85
    result = result.sort_values(["学号", "学期", "课程"]).reset_index(drop=True)
    info["clean_rows"] = len(result)
    return result, info


@st.cache_data(show_spinner=False)
def load_bytes(data: bytes) -> tuple[pd.DataFrame, dict, str]:
    raw, source_type = read_raw(data)
    frame, info = normalize(raw)
    info["source_type"] = source_type
    return frame, info, source_type


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def style_fig(fig, height: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=10, r=70, t=46, b=10),
        font=dict(family="Microsoft YaHei, PingFang SC, Arial, sans-serif", size=13, color="#334155"),
        title=dict(font=dict(color="#0f172a", size=16)),
        plot_bgcolor="white",
        paper_bgcolor="white",
        legend=dict(title_text="", font=dict(color="#334155")),
    )
    fig.update_xaxes(title_font=dict(color="#334155"), tickfont=dict(color="#334155"),
                     gridcolor="#eef1f6", linecolor="#d8dde6")
    fig.update_yaxes(title_font=dict(color="#334155"), tickfont=dict(color="#334155"),
                     gridcolor="#eef1f6", linecolor="#d8dde6")
    try:
        fig.update_coloraxes(colorbar_tickfont=dict(color="#334155"),
                             colorbar_title_font=dict(color="#334155"))
    except Exception:  # noqa: BLE001
        pass
    return fig


def summary_tables(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    major = (frame.groupby("专业")
             .agg(学生数=("学号", "nunique"), 记录数=("成绩", "size"),
                  平均分=("成绩", "mean"), 中位数=("成绩", "median"),
                  及格率=("是否及格", "mean"), 优秀率=("是否优秀", "mean"))
             .reset_index())
    course = (frame.groupby("课程")
              .agg(记录数=("成绩", "size"), 平均分=("成绩", "mean"),
                   及格率=("是否及格", "mean"), 优秀率=("是否优秀", "mean"))
              .reset_index())
    student = (frame.groupby(["学号", "姓名", "专业", "班级"])
               .agg(平均分=("成绩", "mean"), 课程数=("课程", "nunique"),
                    最高分=("成绩", "max"), 最低分=("成绩", "min"))
               .reset_index())
    return major, course, student


def main() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.sidebar.markdown("## 🎓 校园成绩分析\n上传成绩表，自动清洗并出图")

    uploaded = st.sidebar.file_uploader("上传成绩表（CSV / Excel）", type=["csv", "xlsx", "xls"])
    use_demo = st.sidebar.checkbox("使用示例数据", value=True, disabled=uploaded is not None)
    st.sidebar.caption("示例：3 个专业 × 6 个班级 × 180 名学生 × 2 学期 × 6 门课")

    data_bytes = None
    source_name = ""
    if uploaded is not None:
        data_bytes = uploaded.getvalue()
        source_name = uploaded.name
    elif use_demo and SAMPLE.exists():
        data_bytes = SAMPLE.read_bytes()
        source_name = SAMPLE.name

    if data_bytes is None:
        st.markdown("""
        <div class="hero"><h1>校园成绩分析看板</h1>
        <p>上传一份成绩表，自动完成清洗、筛选、统计和可视化。</p></div>
        """, unsafe_allow_html=True)
        st.info("请在左侧上传成绩 CSV / Excel，或者勾选“使用示例数据”。")
        st.markdown("""
### 支持的表结构
- 长表：学号、姓名、专业、班级、学期、课程、成绩
- 宽表：学号、姓名、专业、班级 + 多列课程成绩（自动展开成长表）
- 只有“成绩”一列也能用
""")
        return

    try:
        frame, info, source_type = load_bytes(data_bytes)
    except Exception as exc:  # noqa: BLE001
        st.error(f"读取失败：{exc}")
        return

    if frame.empty:
        st.error("清洗后没有有效成绩（成绩需要在 0–100 之间）。请检查数据。")
        return

    st.markdown(f"""
    <div class="hero">
      <h1>校园成绩分析看板</h1>
      <p>数据来源：{source_name}　·　自动识别并清洗：学号 / 专业 / 班级 / 学期 / 课程 / 成绩</p>
    </div>
    """, unsafe_allow_html=True)

    # 侧栏筛选
    st.sidebar.markdown("### 筛选条件")
    majors = sorted(frame["专业"].fillna("未填写").unique())
    selected_majors = st.sidebar.multiselect("专业", majors, default=majors)
    classes = sorted(frame["班级"].fillna("未填写").unique())
    selected_classes = st.sidebar.multiselect("班级", classes, default=classes)
    courses = sorted(frame["课程"].fillna("未填写").unique())
    selected_courses = st.sidebar.multiselect("课程", courses, default=courses)
    terms = sorted(frame["学期"].fillna("未填写").unique())
    selected_term = st.sidebar.selectbox("学期", ["全部"] + terms)

    view = frame[frame["专业"].isin(selected_majors)
                 & frame["班级"].isin(selected_classes)
                 & frame["课程"].isin(selected_courses)]
    if selected_term != "全部":
        view = view[view["学期"] == selected_term]

    st.sidebar.markdown("### 数据质量")
    notes = []
    notes.append(f"原始 {info['raw_rows']:,} 行，清洗后 {info['clean_rows']:,} 行")
    if info.get("missing_score"):
        notes.append(f"成绩缺失 {info['missing_score']} 行")
    if info.get("invalid_score"):
        notes.append(f"成绩超出 0–100：{info['invalid_score']} 行")
    if info.get("duplicates"):
        notes.append(f"完全重复 {info['duplicates']} 行")
    st.sidebar.markdown(f"<div class='quality'>{'；'.join(notes)}</div>", unsafe_allow_html=True)
    if info.get("notes"):
        st.sidebar.caption("；".join(info["notes"]))

    if view.empty:
        st.warning("当前筛选条件下没有数据，请放宽筛选。")
        return

    # KPI
    total_students = view["学号"].nunique()
    avg_score = view["成绩"].mean()
    pass_rate = view["是否及格"].mean()
    excellent_rate = view["是否优秀"].mean()
    kpi_cards = [
        ("学生数", f"{total_students:,}", "去重学号"),
        ("平均分", f"{avg_score:.1f}", "0–100"),
        ("及格率", pct(pass_rate), "≥60"),
        ("优秀率(≥85)", pct(excellent_rate), "≥85"),
        ("课程数", f"{view['课程'].nunique()}", "当前筛选"),
    ]
    kpi_html = '<div class="kpi-grid">' + ''.join(
        f'<div class="kpi"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="hint">{hint}</div></div>'
        for label, value, hint in kpi_cards) + '</div>'
    st.markdown(kpi_html, unsafe_allow_html=True)

    major_stats, course_stats, student_stats = summary_tables(view)
    student_stats = student_stats.sort_values("平均分", ascending=False)

    # 自动结论
    strongest = major_stats.sort_values("平均分", ascending=False).iloc[0]
    weakest = major_stats.sort_values("平均分").iloc[0]
    worst_course = course_stats.sort_values("及格率").iloc[0]
    best_course = course_stats.sort_values("平均分", ascending=False).iloc[0]
    diff = strongest["平均分"] - weakest["平均分"]
    insights = [
        f"平均分最高的是「{strongest['专业']}」（{strongest['平均分']:.1f}），最低的是「{weakest['专业']}」（{weakest['平均分']:.1f}），相差 {diff:.1f} 分。",
        f"及格率最低的课程是「{worst_course['课程']}」（{pct(worst_course['及格率'])}），平均分最高的是「{best_course['课程']}」（{best_course['平均分']:.1f}）。",
        f"整体优秀率（≥85）为 {pct(excellent_rate)}，及格率 {pct(pass_rate)}；当前共 {len(view):,} 条成绩记录。",
    ]
    st.markdown('<div class="insight"><h4>自动结论</h4><ul>'
                + "".join(f"<li>{x}</li>" for x in insights) + "</ul></div>",
                unsafe_allow_html=True)

    # 图表
    course_sorted = course_stats.sort_values("平均分")
    fig_course = px.bar(course_sorted, x="平均分", y="课程", orientation="h",
                        text="平均分", color="平均分", color_continuous_scale="Blues",
                        title="各课程平均分")
    fig_course.update_traces(texttemplate="%{text:.1f}", textposition="outside")
    fig_course.update_coloraxes(showscale=False)
    fig_course.update_xaxes(range=[0, max(course_sorted["平均分"].max() * 1.18, 1)])
    style_fig(fig_course, 380)

    major_sorted = major_stats.sort_values("平均分", ascending=False)
    fig_major = px.bar(major_sorted, x="专业", y="平均分", text="平均分",
                       color="专业", color_discrete_sequence=px.colors.qualitative.Set2,
                       title="各专业平均分")
    fig_major.update_traces(texttemplate="%{text:.1f}", textposition="outside")
    fig_major.update_layout(showlegend=False)
    fig_major.update_yaxes(range=[0, max(major_sorted["平均分"].max() * 1.18, 1)])
    style_fig(fig_major, 360)

    fig_dist = px.histogram(view, x="成绩", nbins=20, title="成绩分布",
                            labels={"成绩": "成绩", "count": "人数"})
    fig_dist.update_layout(barmode="overlay")
    style_fig(fig_dist, 340)

    fig_box = px.box(view, x="专业", y="成绩", color="专业", points="outliers",
                     title="各专业成绩分布（箱线图）",
                     color_discrete_sequence=px.colors.qualitative.Set2)
    fig_box.update_layout(showlegend=False)
    style_fig(fig_box, 380)

    fig_class = px.bar(
        view.groupby("班级")["成绩"].mean().reset_index().sort_values("成绩"),
        x="成绩", y="班级", orientation="h", text="成绩",
        title="各班级平均分",
    )
    fig_class.update_traces(texttemplate="%{text:.1f}", textposition="outside")
    fig_class.update_xaxes(range=[0, max(view.groupby("班级")["成绩"].mean().max() * 1.18, 1)])
    style_fig(fig_class, 360)

    # 课程及格率
    fig_pass = px.bar(
        course_stats.sort_values("及格率"),
        x="及格率", y="课程", orientation="h", text="及格率",
        title="各课程及格率",
    )
    fig_pass.update_traces(texttemplate="%{text:.1%}", textposition="outside")
    fig_pass.update_layout(xaxis_tickformat=".0%")
    fig_pass.update_xaxes(range=[0, 1.18])
    style_fig(fig_pass, 340)

    # 专业 × 课程热力图
    heat = view.pivot_table(index="专业", columns="课程", values="成绩", aggfunc="mean")
    fig_heat = px.imshow(heat.round(1), text_auto=".1f", aspect="auto",
                         color_continuous_scale="Blues", title="专业 × 课程 平均分热力图")
    style_fig(fig_heat, 360)

    # 学期趋势
    fig_term = None
    if view["学期"].nunique() > 1:
        term = view.groupby("学期")["成绩"].mean().reset_index()
        fig_term = px.line(term, x="学期", y="成绩", markers=True, text="成绩",
                           title="各学期平均分趋势")
        fig_term.update_traces(texttemplate="%{text:.1f}", textposition="top center")
        style_fig(fig_term, 340)

    # 排行榜
    top10 = student_stats.head(10).sort_values("平均分")
    fig_top = px.bar(top10, x="平均分", y="姓名", orientation="h", text="平均分",
                     title="平均分 Top 10 学生", color="平均分",
                     color_continuous_scale="Blues")
    fig_top.update_traces(texttemplate="%{text:.1f}", textposition="outside")
    fig_top.update_coloraxes(showscale=False)
    fig_top.update_xaxes(range=[0, max(top10["平均分"].max() * 1.18, 1)])
    style_fig(fig_top, 380)

    tab1, tab2, tab3, tab4, tab5 = st.tabs(["总览", "专业与班级", "课程分析", "学生排名", "数据明细"])

    with tab1:
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(fig_course, width="stretch", key='course_overview')
        with c2:
            st.plotly_chart(fig_major, width="stretch", key='major_overview')
        c3, c4 = st.columns(2)
        with c3:
            st.plotly_chart(fig_dist, width="stretch", key='dist_overview')
        with c4:
            st.plotly_chart(fig_box, width="stretch", key='box_overview')
        if fig_term is not None:
            st.plotly_chart(fig_term, width="stretch", key='term_overview')

    with tab2:
        st.markdown("### 专业汇总")
        display_major = major_stats.copy()
        display_major["平均分"] = display_major["平均分"].round(1)
        display_major["中位数"] = display_major["中位数"].round(1)
        display_major["及格率"] = display_major["及格率"].map(lambda x: f"{x * 100:.1f}%")
        display_major["优秀率"] = display_major["优秀率"].map(lambda x: f"{x * 100:.1f}%")
        st.dataframe(display_major.sort_values("平均分", ascending=False),
                     width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(fig_box, width="stretch", key='box_major')
        with c2:
            st.plotly_chart(fig_class, width="stretch", key='class_major')
        st.plotly_chart(fig_heat, width="stretch", key='heat_major')

    with tab3:
        display_course = course_stats.copy()
        for col in ("平均分",):
            display_course[col] = display_course[col].round(1)
        for col in ("及格率", "优秀率"):
            display_course[col] = display_course[col].map(lambda x: f"{x * 100:.1f}%")
        st.dataframe(display_course.sort_values("平均分", ascending=False),
                     width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(fig_course, width="stretch", key='course_tab')
        with c2:
            st.plotly_chart(fig_pass, width="stretch", key='pass_tab')
        st.plotly_chart(fig_heat, width="stretch", key='heat_tab')

    with tab4:
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(fig_top, width="stretch", key='top_tab')
        with c2:
            st.markdown("### 学生成绩总表")
            ranking = student_stats.copy()
            ranking["平均分"] = ranking["平均分"].round(1)
            ranking["最高分"] = ranking["最高分"].round(1)
            ranking["最低分"] = ranking["最低分"].round(1)
            ranking = ranking.reset_index(drop=True)
            ranking.insert(0, "名次", range(1, len(ranking) + 1))
            st.dataframe(ranking.head(60), width="stretch", hide_index=True,
                         height=430)
        st.download_button(
            "下载学生排名 CSV",
            data=student_stats.to_csv(index=False).encode("utf-8-sig"),
            file_name="学生成绩排名.csv",
            mime="text/csv",
        )

    with tab5:
        st.markdown("### 数据质量与明细")
        st.markdown(
            f"<div class='quality'>原始 {info['raw_rows']:,} 行，清洗后 {info['clean_rows']:,} 行；"
            f"缺失成绩 {info.get('missing_score', 0)} 行；超出范围 {info.get('invalid_score', 0)} 行；"
            f"重复 {info.get('duplicates', 0)} 行。</div>",
            unsafe_allow_html=True,
        )
        st.dataframe(view, width="stretch", hide_index=True, height=420)

        # 导出
        st.download_button(
            "下载清洗后的明细 CSV",
            data=view.to_csv(index=False).encode("utf-8-sig"),
            file_name="清洗后的成绩明细.csv",
            mime="text/csv",
        )
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            view.to_excel(writer, sheet_name="清洗后数据", index=False)
            major_stats.to_excel(writer, sheet_name="专业汇总", index=False)
            course_stats.to_excel(writer, sheet_name="课程汇总", index=False)
            student_stats.to_excel(writer, sheet_name="学生排名", index=False)
        st.download_button(
            "下载汇总 Excel",
            data=buffer.getvalue(),
            file_name="校园成绩分析汇总.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


if __name__ == "__main__":
    main()
