# Kubernetes Agentic AI Auto-Healer & Cluster Investigator

🤖 **An intelligent Kubernetes cluster monitoring and auto-remediation system powered by open-source LLMs**

## 🎯 Overview

This project implements an autonomous AI agent that monitors Kubernetes clusters, performs intelligent root cause analysis (RCA), and executes auto-remediation actions using open-source LLMs like Llama3, Mixtral, or Qwen.

## ✨ Features

- **Autonomous Monitoring**: Real-time detection of K8s issues (CrashLoopBackOff, OOMKill, etc.)
- **Intelligent RCA**: AI-powered analysis using open-source LLMs
- **Auto-Remediation**: Safe, automated fixes for common issues
- **Chat Interface**: Interactive debugging via CLI and REST API
- **Observability**: Integration with Prometheus, Loki, and kube-state-metrics
- **Tool-based Agent**: LangChain-powered agent with K8s tools

## 🏗️ Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Prometheus    │    │      Loki       │    │ kube-state-     │
│   (Metrics)     │    │     (Logs)      │    │   metrics       │
└─────────┬───────┘    └─────────┬───────┘    └─────────┬───────┘
          │                      │                      │
          └──────────────────────┼──────────────────────┘
                                 │
                    ┌─────────────┴───────────────┐
                    │     AI Agent Core           │
                    │  ┌─────────────────────────┐│
                    │  │    LLM Engine           ││
                    │  │  (Llama3/Mixtral)      ││
                    │  └─────────────────────────┘│
                    │  ┌─────────────────────────┐│
                    │  │   Tool Framework        ││
                    │  │   (LangChain)           ││
                    │  └─────────────────────────┘│
                    └─────────────┬───────────────┘
                                  │
                    ┌─────────────┴───────────────┐
                    │    Kubernetes API           │
                    │   (Auto-Remediation)        │
                    └─────────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites
- Kubernetes cluster (Minikube/K3s)
- Docker
- Python 3.9+
- Ollama (for local LLM)

### 1. Setup Environment
```bash
chmod +x scripts/setup.sh
./scripts/setup.sh
ollama pull llama3
```

### 2. Deploy Monitoring Stack
```bash
kubectl apply -f manifests/prometheus.yaml
kubectl apply -f manifests/loki.yaml
```

### 3. Deploy AI Agent
```bash
kubectl apply -f manifests/rbac.yaml
kubectl apply -f manifests/agent-deployment.yaml
```

### 4. Test the Agent
```bash
python api/cli.py --query "Why is my pod failing?"
```

## 🛠️ Usage Examples

### Chat Interface
```bash
$ python api/cli.py
🤖 K8s AI Agent > Why is pod nginx-deployment-xxx failing?

🔍 Analyzing pod nginx-deployment-xxx...

**Root Cause Analysis:**
- Pod is in CrashLoopBackOff state
- Container exits with code 1
- Log shows: "nginx: [emerg] bind() to 0.0.0.0:80 failed (13: Permission denied)"

**Recommended Actions:**
1. Add securityContext with runAsUser: 101
2. Use non-privileged port (8080)

**Auto-Remediation:**
✅ Applied security context patch
✅ Pod restarted successfully
```

## 🧪 Demo Scenarios

### Scenario 1: CrashLoopBackOff
```bash
kubectl run test-pod --image=nginx --port=80
# Agent detects and fixes permission issues
```

### Scenario 2: OOMKill
```bash
kubectl run memory-hog --image=progrium/stress --limits=memory=100Mi
# Agent increases memory limits automatically
```

## 🔧 Configuration

Edit `agent/config.py`:
```python
LLM_MODEL = "llama3"
LLM_BASE_URL = "http://localhost:11434"
AUTO_HEAL_ENABLED = True
SAFE_MODE = True
```

## 🧪 Testing
```bash
python -m pytest tests/ -v
```

## 📄 License
MIT License
