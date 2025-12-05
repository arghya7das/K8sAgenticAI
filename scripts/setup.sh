#!/bin/bash

# Kubernetes AI Agent Setup Script

set -e

echo "🚀 Setting up Kubernetes AI Agent..."

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    print_status "Checking prerequisites..."
    
    # Check if kubectl is installed
    if ! command -v kubectl &> /dev/null; then
        print_error "kubectl is not installed. Please install kubectl first."
        exit 1
    fi
    
    # Check if docker is installed
    if ! command -v docker &> /dev/null; then
        print_error "Docker is not installed. Please install Docker first."
        exit 1
    fi
    
    # Check if python3 is installed
    if ! command -v python3 &> /dev/null; then
        print_error "Python 3 is not installed. Please install Python 3.9+ first."
        exit 1
    fi
    
    # Check if pip is installed
    if ! command -v pip &> /dev/null; then
        print_error "pip is not installed. Please install pip first."
        exit 1
    fi
    
    print_success "All prerequisites are installed"
}

# Install Python dependencies
install_python_deps() {
    print_status "Installing Python dependencies..."
    
    # Create virtual environment if it doesn't exist
    if [ ! -d "venv" ]; then
        python3 -m venv venv
        print_success "Created virtual environment"
    fi
    
    # Activate virtual environment
    source venv/bin/activate
    
    # Install dependencies
    pip install --upgrade pip
    pip install -r requirements.txt
    
    print_success "Python dependencies installed"
}

# Setup Ollama (if not already installed)
setup_ollama() {
    print_status "Setting up Ollama..."
    
    if ! command -v ollama &> /dev/null; then
        print_status "Installing Ollama..."
        curl -fsSL https://ollama.ai/install.sh | sh
        print_success "Ollama installed"
    else
        print_success "Ollama already installed"
    fi
    
    # Start Ollama service
    print_status "Starting Ollama service..."
    ollama serve &
    sleep 5
    
    # Pull Llama3 model
    print_status "Pulling Llama3 model (this may take a while)..."
    ollama pull llama3
    print_success "Llama3 model ready"
}

# Build Docker image
build_docker_image() {
    print_status "Building Docker image..."
    
    docker build -t k8s-ai-agent:latest .
    
    print_success "Docker image built successfully"
}

# Setup Kubernetes cluster (Minikube)
setup_k8s_cluster() {
    print_status "Setting up Kubernetes cluster..."
    
    # Check if minikube is installed
    if ! command -v minikube &> /dev/null; then
        print_warning "Minikube not found. Please install minikube or use an existing cluster."
        return
    fi
    
    # Start minikube if not running
    if ! minikube status &> /dev/null; then
        print_status "Starting Minikube..."
        minikube start --driver=docker --memory=4096 --cpus=2
        print_success "Minikube started"
    else
        print_success "Minikube already running"
    fi
    
    # Load Docker image into minikube
    print_status "Loading Docker image into Minikube..."
    minikube image load k8s-ai-agent:latest
    print_success "Docker image loaded into Minikube"
}

# Deploy monitoring stack
deploy_monitoring() {
    print_status "Deploying monitoring stack..."
    
    # Deploy Prometheus
    kubectl apply -f manifests/prometheus.yaml
    print_success "Prometheus deployed"
    
    # Deploy Loki
    kubectl apply -f manifests/loki.yaml
    print_success "Loki deployed"
    
    # Wait for deployments to be ready
    print_status "Waiting for monitoring stack to be ready..."
    kubectl wait --for=condition=available --timeout=300s deployment/prometheus
    kubectl wait --for=condition=available --timeout=300s deployment/loki
    kubectl wait --for=condition=available --timeout=300s deployment/kube-state-metrics
    
    print_success "Monitoring stack is ready"
}

# Deploy AI agent
deploy_agent() {
    print_status "Deploying AI agent..."
    
    # Deploy RBAC
    kubectl apply -f manifests/rbac.yaml
    print_success "RBAC configured"
    
    # Deploy agent
    kubectl apply -f manifests/agent-deployment.yaml
    print_success "AI agent deployed"
    
    # Wait for deployment to be ready
    print_status "Waiting for AI agent to be ready..."
    kubectl wait --for=condition=available --timeout=300s deployment/k8s-ai-agent
    
    print_success "AI agent is ready"
}

# Setup port forwarding
setup_port_forwarding() {
    print_status "Setting up port forwarding..."
    
    # Port forward AI agent
    kubectl port-forward service/k8s-ai-agent 8000:8000 &
    AI_AGENT_PID=$!
    
    # Port forward Prometheus
    kubectl port-forward service/prometheus 9090:9090 &
    PROMETHEUS_PID=$!
    
    # Port forward Loki
    kubectl port-forward service/loki 3100:3100 &
    LOKI_PID=$!
    
    print_success "Port forwarding setup complete"
    print_status "AI Agent: http://localhost:8000"
    print_status "Prometheus: http://localhost:9090"
    print_status "Loki: http://localhost:3100"
    
    # Save PIDs for cleanup
    echo $AI_AGENT_PID > .ai-agent.pid
    echo $PROMETHEUS_PID > .prometheus.pid
    echo $LOKI_PID > .loki.pid
}

# Test installation
test_installation() {
    print_status "Testing installation..."
    
    # Wait a bit for services to start
    sleep 10
    
    # Test AI agent health
    if curl -f http://localhost:8000/health &> /dev/null; then
        print_success "AI agent is healthy"
    else
        print_error "AI agent health check failed"
        return 1
    fi
    
    # Test Prometheus
    if curl -f http://localhost:9090/-/healthy &> /dev/null; then
        print_success "Prometheus is healthy"
    else
        print_warning "Prometheus health check failed"
    fi
    
    print_success "Installation test completed"
}

# Cleanup function
cleanup() {
    print_status "Cleaning up port forwarding..."
    
    if [ -f .ai-agent.pid ]; then
        kill $(cat .ai-agent.pid) 2>/dev/null || true
        rm .ai-agent.pid
    fi
    
    if [ -f .prometheus.pid ]; then
        kill $(cat .prometheus.pid) 2>/dev/null || true
        rm .prometheus.pid
    fi
    
    if [ -f .loki.pid ]; then
        kill $(cat .loki.pid) 2>/dev/null || true
        rm .loki.pid
    fi
}

# Trap cleanup on exit
trap cleanup EXIT

# Main setup flow
main() {
    echo "🤖 Kubernetes AI Agent Setup"
    echo "=============================="
    
    check_prerequisites
    install_python_deps
    setup_ollama
    build_docker_image
    setup_k8s_cluster
    deploy_monitoring
    deploy_agent
    setup_port_forwarding
    test_installation
    
    echo ""
    print_success "🎉 Setup completed successfully!"
    echo ""
    echo "Next steps:"
    echo "1. Test the CLI: python api/cli.py --interactive"
    echo "2. Test the API: curl http://localhost:8000/health"
    echo "3. View logs: kubectl logs -f deployment/k8s-ai-agent"
    echo ""
    echo "Press Ctrl+C to stop port forwarding and exit"
    
    # Keep script running for port forwarding
    wait
}

# Run main function
main "$@"