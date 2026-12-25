import os
import re

from groq import RateLimitError
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_groq import ChatGroq
import streamlit as st

# Load Groq API key securely from Streamlit Cloud Secrets
if "GROQ_API_KEY" in st.secrets:
  os.environ["GROQ_API_KEY"] = st.secrets["GROQ_API_KEY"].strip()

from agent import build_agent

# Optional Graphviz import for PNG/SVG rendering & export
try:
  import graphviz

  GRAPHVIZ_AVAILABLE = True
except ImportError:
  GRAPHVIZ_AVAILABLE = False

st.set_page_config(
    page_title="CCNA AI Agent • Groq Edition", page_icon="🌐", layout="wide"
)

st.markdown(
    """
<style>
.stApp { background: radial-gradient(circle at top right, #0f172a, #020617); color: #e2e8f0; }
.hero-card {
    background: linear-gradient(135deg, rgba(14,165,233,0.15), rgba(99,102,241,0.12));
    border: 1px solid rgba(56,189,248,0.3); border-radius: 16px; padding: 20px 24px; margin-bottom: 18px;
}
.hero-title { font-size: 1.85rem; font-weight: 700; color: #f8fafc; margin: 0; }
.hero-sub { color: #94a3b8; font-size: 0.95rem; margin-top: 6px; }
.badge {
    display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 0.75rem;
    font-weight: 600; margin-right: 6px; background: rgba(56,189,248,0.15);
    color: #38bdf8; border: 1px solid rgba(56,189,248,0.35);
}
</style>
""",
    unsafe_allow_html=True,
)

if "agent" not in st.session_state:
  st.session_state.agent = build_agent()
if "messages" not in st.session_state:
  st.session_state.messages = []
if "last_topo" not in st.session_state:
  st.session_state.last_topo = None

with st.sidebar:
  st.markdown("### 📂 Knowledge Base")
  if os.path.exists("./chroma_db"):
    st.info("🟢 ChromaDB Index (`./chroma_db`): Ready")
  else:
    st.warning("🟡 `./chroma_db` not found (RAG tool will wait for upload)")
  if GRAPHVIZ_AVAILABLE:
    st.info("🟢 Graphviz Export (PNG/SVG): Ready")
  else:
    st.warning("🟡 Graphviz not installed (Mermaid only)")
  st.divider()
  if st.button("🗑️ Clear Chat", use_container_width=True):
    st.session_state.messages = []
    st.rerun()

st.markdown(
    """
<div class="hero-card">
    <div class="hero-title">🌐 CCNA AI Studio &amp; Topology Designer</div>
    <div class="hero-sub">100% Free Cloud Edition — Groq API + LangGraph + ChromaDB RAG + Exportable Diagrams</div>
    <div style="margin-top: 10px;">
        <span class="badge">Groq GPT-OSS-20B / Qwen 3.8 27B</span>
        <span class="badge">LangGraph</span>
        <span class="badge">ChromaDB RAG</span>
        <span class="badge">Graphviz PNG/SVG</span>
        <span class="badge">Mermaid</span>
    </div>
</div>
""",
    unsafe_allow_html=True,
)

tab_chat, tab_draw, tab_lab = st.tabs(
    ["💬 AI Agent Chat", "🎨 Draw Network Topology", "🧪 Benchmark Scenarios"]
)

# ---------------------------------------------------------
# TAB 1: Chat Interface
# ---------------------------------------------------------
with tab_chat:
  for msg in st.session_state.messages:
    with st.chat_message(
        "user" if isinstance(msg, HumanMessage) else "assistant"
    ):
      st.markdown(msg.content)

  user_input = st.chat_input(
      "Ask about OSPF, VLANs, ACLs, NAT, or subnetting..."
  )
  if user_input:
    st.session_state.messages.append(HumanMessage(content=user_input))
    with st.chat_message("user"):
      st.markdown(user_input)
    with st.chat_message("assistant"):
      with st.spinner("Running Groq LangGraph agent..."):
        try:
          result = st.session_state.agent.invoke(
              {"messages": st.session_state.messages}
          )
          reply = result["messages"][-1].content
          st.markdown(reply)
          st.session_state.messages.append(AIMessage(content=reply))
        except RateLimitError:
          st.warning(
              "⏳ Groq free-tier rate limit reached. Please wait a few minutes"
              " and try again."
          )

# ---------------------------------------------------------
# TAB 2: Network Topology Drawer (Graphviz + Mermaid + Export)
# ---------------------------------------------------------
with tab_draw:
  st.subheader("Draw, Cluster & Export Any Network Topology")
  st.caption(
      "Choose Graphviz DOT for OSPF Area / VLAN cluster boxes with PNG & SVG"
      " downloads, or Mermaid for quick web diagrams."
  )

  col_opt1, col_opt2 = st.columns([2, 1])
  with col_opt1:
    topo_prompt = st.text_area(
        "What network do you want to draw?",
        value=(
            "Draw an OSPF multi-area topology with Area 0 (R1, R2) and Area 10"
            " (R2, R3) using /30 transit links and a LAN on R3"
            " (192.168.10.0/24). Label all interfaces and IPs."
        ),
        height=100,
    )
  with col_opt2:
    engine = st.radio(
        "Diagram Engine",
        ["Graphviz DOT (PNG/SVG Export)", "Mermaid (Quick Web)"],
        index=0 if GRAPHVIZ_AVAILABLE else 1,
    )

  if st.button("🚀 Generate Topology Diagram", type="primary"):
    with st.spinner("Designing your network topology..."):
      llm = ChatGroq(
          model="qwen/qwen3.8-27b",
          temperature=0,
          reasoning_format="hidden",
      )

      if engine.startswith("Graphviz"):
        sys_msg = (
            """You are a Cisco CCNA Network Architect.
Return TWO sections:
1. A valid Graphviz DOT diagram wrapped strictly in ```dot ... ``` using `digraph G` or `graph G` with `rankdir=LR;`, clean node shapes (`box` for routers, `ellipse` for switches, `note` for PCs/LANs), dark-friendly styling (light fill, crisp borders), and `subgraph cluster_...` blocks for OSPF Areas or VLANs. Label every edge with interface names and IPs.
2. A concise IP Addressing Table and starter Cisco IOS configuration snippet for Packet Tracer/GNS3."""
        )
      else:
        sys_msg = (
            """You are a Cisco CCNA Network Architect.
Return TWO sections:
1. A valid Mermaid diagram wrapped strictly in ```mermaid ... ``` using `graph LR` or `graph TD`. Label links with interface names and IPs/VLANs. Keep node IDs simple (e.g., R1, SW1, PC1).
2. A concise IP Addressing Table and starter Cisco IOS configuration snippet for Packet Tracer/GNS3."""
        )

      try:
        res = llm.invoke(
            [SystemMessage(content=sys_msg), HumanMessage(content=topo_prompt)]
        ).content
      except RateLimitError:
        st.warning(
            "⏳ Groq free-tier rate limit reached. Please wait a few minutes"
            " and try again."
        )
        st.stop()

      dot_match = re.search(
          r"```(?:dot|graphviz)\s*(.*?)\s*```", res, re.DOTALL | re.IGNORECASE
      )
      mermaid_match = re.search(
          r"```mermaid\s*(.*?)\s*```", res, re.DOTALL | re.IGNORECASE
      )

      if dot_match:
        code_str = dot_match.group(1).strip()
        notes = re.sub(
            r"```(?:dot|graphviz)\s*.*?\s*```",
            "",
            res,
            flags=re.DOTALL | re.IGNORECASE,
        ).strip()
        st.session_state.last_topo = {
            "type": "dot",
            "code": code_str,
            "notes": notes,
        }
      elif mermaid_match:
        code_str = mermaid_match.group(1).strip()
        notes = re.sub(
            r"```mermaid\s*.*?\s*```", "", res, flags=re.DOTALL | re.IGNORECASE
        ).strip()
        st.session_state.last_topo = {
            "type": "mermaid",
            "code": code_str,
            "notes": notes,
        }
      else:
        st.session_state.last_topo = {"type": "raw", "code": "", "notes": res}

  if st.session_state.last_topo:
    topo = st.session_state.last_topo
    st.markdown("### 🗺️ Generated Topology")

    if topo["type"] == "dot":
      st.graphviz_chart(topo["code"], use_container_width=True)

      btn_col1, btn_col2, btn_col3 = st.columns(3)
      if GRAPHVIZ_AVAILABLE:
        try:
          src = graphviz.Source(topo["code"])
          svg_bytes = src.pipe(format="svg")
          png_bytes = src.pipe(format="png")
          with btn_col1:
            st.download_button(
                "⬇️ Download SVG",
                data=svg_bytes,
                file_name="ccna_topology.svg",
                mime="image/svg+xml",
                use_container_width=True,
            )
          with btn_col2:
            st.download_button(
                "⬇️ Download PNG",
                data=png_bytes,
                file_name="ccna_topology.png",
                mime="image/png",
                use_container_width=True,
            )
        except Exception as e:
          st.warning(
              "Image export unavailable (ensure system `graphviz` binary is"
              f" installed): {e}"
          )
      with btn_col3:
        st.download_button(
            "⬇️ Download .DOT",
            data=topo["code"].encode("utf-8"),
            file_name="ccna_topology.dot",
            mime="text/plain",
            use_container_width=True,
        )

      with st.expander("View Raw Graphviz DOT Code"):
        st.code(topo["code"], language="dot")

    elif topo["type"] == "mermaid":
      st.mermaid_chart(topo["code"], width="stretch")
      st.download_button(
          "⬇️ Download .MMD (Mermaid)",
          data=topo["code"].encode("utf-8"),
          file_name="ccna_topology.mmd",
          mime="text/plain",
      )
      with st.expander("View Raw Mermaid Code"):
        st.code(topo["code"], language="mermaid")

    if topo["notes"]:
      st.markdown(topo["notes"])

# ---------------------------------------------------------
# TAB 3: Benchmark Scenarios
# ---------------------------------------------------------
with tab_lab:
  scenarios = [
      (
          "OSPF EXSTART/EXCHANGE",
          (
              "R1 shows OSPF neighbor 2.2.2.2 stuck in EXSTART. Use"
              " run_readonly_show on R1 with 'show ip ospf neighbor' and"
              " diagnose."
          ),
      ),
      (
          "VLAN Trunk Missing",
          (
              "SW1 cannot pass VLAN 30 across trunk Gi0/1. Run 'show interfaces"
              " trunk' on SW1 and propose a minimal fix with rollback."
          ),
      ),
      (
          "NAT Translation Empty",
          (
              "Internal hosts have no internet access. Run 'show ip nat"
              " translations' on R1 and diagnose."
          ),
      ),
      (
          "ACL Blocking HTTP",
          (
              "Web traffic is blocked. Run 'show access-lists' on R1 and"
              " propose a surgical fix."
          ),
      ),
      (
          "Subnetting Verification",
          (
              "Calculate the exact subnet mask, wildcard mask, broadcast, and"
              " usable range for 10.20.30.0/27."
          ),
      ),
  ]
  for title, prompt in scenarios:
    with st.expander(f"🔹 {title}"):
      st.code(prompt)
      if st.button(f"Run '{title}'", key=title):
        try:
          st.session_state.messages.append(HumanMessage(content=prompt))
          result = st.session_state.agent.invoke(
              {"messages": st.session_state.messages}
          )
          st.session_state.messages.append(
              AIMessage(content=result["messages"][-1].content)
          )
          st.success("Done! Open the **AI Agent Chat** tab to view the answer.")
        except RateLimitError:
          st.warning(
              "⏳ Groq free-tier rate limit reached. Please wait a few minutes"
              " and try again."
          )
