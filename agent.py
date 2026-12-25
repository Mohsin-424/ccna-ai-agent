import os
import ipaddress
from typing import Annotated, TypedDict

from langchain_groq import ChatGroq
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import StateGraph, START
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

DB_DIR = "./chroma_db"
import zipfile
import gdown

DB_DIR = "./chroma_db"
# Replace with your actual Google Drive File ID from Step 1
GDRIVE_FILE_ID = "1ABC123xyz456_FILE_ID"

import os
import zipfile
import gdown

#GDRIVE_FILE_ID = "18XA-6ej0oVpuy2hx7D0et5IUrCI6w8jw"


#def ensure_chroma_db():
 # if not os.path.exists(DB_DIR):
  #  os.makedirs(DB_DIR, exist_ok=True)
    #zip_path = "chroma_db.zip"
   # url = f"https://drive.google.com/uc?id={GDRIVE_FILE_ID}"
   # gdown.download(url, zip_path, quiet=False)
   # with zipfile.ZipFile(zip_path, "r") as zf:
   #   zf.extractall(".")
   # os.remove(zip_path)


ensure_chroma_db()
GDRIVE_FILE_ID = "18XA-6ej0oVpuy2hx7D0et5IUrCI6w8jw"

def ensure_chroma_db():
  if not os.path.exists(DB_DIR):
    os.makedirs(DB_DIR, exist_ok=True)
    zip_path = "chroma_db.zip"
    gdown.download(id=GDRIVE_FILE_ID, output=zip_path, quiet=False, fuzzy=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
      zf.extractall(".")
    os.remove(zip_path)
      
ensure_chroma_db()
EMBEDDINGS = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")


@tool
def search_ccna_knowledge(query: str) -> str:
    """Search the indexed CCNA PDFs and DOCX study guides for commands, concepts, and troubleshooting steps."""
    if not os.path.exists(DB_DIR):
        return "Knowledge base not found at './chroma_db'. Please upload your pre-built chroma_db folder to the repository."
    vectorstore = Chroma(persist_directory=DB_DIR, embedding_function=EMBEDDINGS)
    results = vectorstore.similarity_search(query, k=4)
    if not results:
        return "No relevant sections found."
    return "\n\n---\n\n".join(
        f"[Source {i}: {doc.metadata.get('source_file', 'Unknown')} | Page {doc.metadata.get('page', 'N/A')}]\n{doc.page_content}"
        for i, doc in enumerate(results, 1)
    )


@tool
def calculate_subnet(cidr: str) -> str:
    """Calculate exact IPv4/IPv6 subnet details (network ID, broadcast, subnet mask, wildcard mask, usable hosts)."""
    try:
        net = ipaddress.ip_network(cidr, strict=False)
        hosts = list(net.hosts())
        return (
            f"CIDR: {net}\n"
            f"Network Address: {net.network_address}\n"
            f"Broadcast Address: {net.broadcast_address}\n"
            f"Subnet Mask: {net.netmask}\n"
            f"Wildcard Mask: {net.hostmask}\n"
            f"First Usable Host: {hosts[0] if hosts else 'N/A'}\n"
            f"Last Usable Host: {hosts[-1] if hosts else 'N/A'}\n"
            f"Total Usable Hosts: {max(0, net.num_addresses - 2)}"
        )
    except ValueError as e:
        return f"Invalid CIDR '{cidr}': {e}"


@tool
def run_readonly_show(device: str, command: str) -> str:
    """Safely simulate executing a read-only Cisco IOS 'show' command on a lab device."""
    cmd = command.strip().lower()
    if not cmd.startswith("show "):
        return "GUARDRAIL BLOCKED: Only read-only 'show' commands are permitted. Write commands require human approval."
    outputs = {
        "show ip ospf neighbor": f"{device}# show ip ospf neighbor\nNeighbor ID  Pri  State       Dead Time  Address     Interface\n2.2.2.2        1  EXSTART/DR  00:00:34   10.0.12.2   GigabitEthernet0/0",
        "show interfaces trunk": f"{device}# show interfaces trunk\nPort   Mode  Encapsulation  Status    Native vlan\nGi0/1  on    802.1q         trunking  99\nVlans allowed on trunk: 1,10,20",
        "show ip nat translations": f"{device}# show ip nat translations\n(Empty table - 0 active translations)",
        "show access-lists": f"{device}# show access-lists\nExtended IP access list BLOCK_HTTP\n  10 deny tcp 192.168.10.0 0.0.0.255 any eq www\n  20 permit ip any any",
    }
    for k, v in outputs.items():
        if k in cmd:
            return v
    return f"{device}# {command}\n% Simulated output: Interface up/up, no anomalies detected."


TOOLS = [search_ccna_knowledge, calculate_subnet, run_readonly_show]

SYSTEM_PROMPT = """You are an MSAI-grade Cisco CCNA AI Troubleshooting & Tutor Agent.
1. Always search the CCNA knowledge base using `search_ccna_knowledge` and cite the exact source filename.
2. Never do subnetting math in your head—always call `calculate_subnet`.
3. Enforce a READ-ONLY autonomy boundary: use `run_readonly_show` to inspect state. When proposing fixes, always output:
   - Root Cause Analysis
   - Exact Cisco IOS Fix Commands (requiring human approval)
   - Rollback Command"""


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def build_agent():
    llm = ChatGroq(
        model="openai/gpt-oss-120b",
        temperature=0,
    ).bind_tools(TOOLS)

    def chatbot_node(state: AgentState):
        return {"messages": [llm.invoke([SystemMessage(content=SYSTEM_PROMPT)] + state["messages"])]}

    graph = StateGraph(AgentState)
    graph.add_node("agent", chatbot_node)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile()
