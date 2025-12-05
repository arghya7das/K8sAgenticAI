#!/bin/bash

# Kubernetes AI Agent Deployment Script

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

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

# Configuration
NAMESPACE=${NAMESPACE:-default}
IMAGE_TAG=${IMAGE_TAG:-latest}
REGISTRY=${REGISTRY:-}

# Build and push image
build_and_push() {
    print_status "Building Docker image..."
    
    if [ -n "$REGISTRY" ]; then
        IMAGE_NAME="$REGISTRY/k8s-ai-agent:$IMAGE_TAG"
    else
        IMAGE_NAME="k8s-ai-agent:$IMAGE_TAG"
    fi
    
    docker build -t "$IMAGE_NAME" .
    
    if [ -n "$REGISTRY" ]; then
        print_status "Pushing image to registry..."
        docker push "$IMAGE_NAME"
        print_success "Image pushed to $IMAGE_NAME"
    else
        print_success "Image built as $IMAGE_NAME"
    fi
}

# Deploy to Kubernetes
deploy_k8s() {
    print_status "Deploying to Kubernetes namespace: $NAMESPACE"
    
    # Create namespace if it doesn't exist
    kubectl create namespace "$NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -
    
    # Update image in deployment manifest
    if [ -n "$REGISTRY" ]; then
        sed -i.bak "s|k8s-ai-agent:latest|$REGISTRY/k8s-ai-agent:$IMAGE_TAG|g" manifests/agent-deployment.yaml
    fi
    
    # Deploy RBAC
    print_status "Deploying RBAC..."
    kubectl apply -f manifests/rbac.yaml -n "$NAMESPACE"
    
    # Deploy monitoring stack
    print_status "Deploying monitoring stack..."
    kubectl apply -f manifests/prometheus.yaml -n "$NAMESPACE"
    kubectl apply -f manifests/loki.yaml -n "$NAMESPACE"
    
    # Deploy AI agent
    print_status "Deploying AI agent..."
    kubectl apply -f manifests/agent-deployment.yaml -n "$NAMESPACE"
    
    # Restore original manifest
    if [ -f manifests/agent-deployment.yaml.bak ]; then
        mv manifests/agent-deployment.yaml.bak manifests/agent-deployment.yaml
    fi
    
    print_success "Deployment completed"
}

# Wait for deployments
wait_for_deployments() {
    print_status "Waiting for deployments to be ready..."
    
    kubectl wait --for=condition=available --timeout=300s deployment/prometheus -n "$NAMESPACE"
    kubectl wait --for=condition=available --timeout=300s deployment/loki -n "$NAMESPACE"
    kubectl wait --for=condition=available --timeout=300s deployment/kube-state-metrics -n "$NAMESPACE"
    kubectl wait --for=condition=available --timeout=300s deployment/k8s-ai-agent -n "$NAMESPACE"
    
    print_success "All deployments are ready"
}

# Show deployment status
show_status() {
    print_status "Deployment Status:"
    echo ""
    
    kubectl get pods -n "$NAMESPACE" -l app=k8s-ai-agent
    kubectl get pods -n "$NAMESPACE" -l app=prometheus
    kubectl get pods -n "$NAMESPACE" -l app=loki
    kubectl get pods -n "$NAMESPACE" -l app=kube-state-metrics
    
    echo ""
    print_status "Services:"
    kubectl get services -n "$NAMESPACE"
    
    echo ""
    print_status "To access the AI agent:"
    echo "kubectl port-forward service/k8s-ai-agent 8000:8000 -n $NAMESPACE"
    
    echo ""
    print_status "To view logs:"
    echo "kubectl logs -f deployment/k8s-ai-agent -n $NAMESPACE"
}

# Cleanup deployment
cleanup() {
    print_warning "Cleaning up deployment..."
    
    kubectl delete -f manifests/agent-deployment.yaml -n "$NAMESPACE" --ignore-not-found=true
    kubectl delete -f manifests/prometheus.yaml -n "$NAMESPACE" --ignore-not-found=true
    kubectl delete -f manifests/loki.yaml -n "$NAMESPACE" --ignore-not-found=true
    kubectl delete -f manifests/rbac.yaml -n "$NAMESPACE" --ignore-not-found=true
    
    print_success "Cleanup completed"
}

# Main function
main() {
    case "${1:-deploy}" in
        "build")
            build_and_push
            ;;
        "deploy")
            build_and_push
            deploy_k8s
            wait_for_deployments
            show_status
            ;;
        "status")
            show_status
            ;;
        "cleanup")
            cleanup
            ;;
        "redeploy")
            cleanup
            sleep 5
            build_and_push
            deploy_k8s
            wait_for_deployments
            show_status
            ;;
        *)
            echo "Usage: $0 {build|deploy|status|cleanup|redeploy}"
            echo ""
            echo "Commands:"
            echo "  build     - Build and optionally push Docker image"
            echo "  deploy    - Build and deploy to Kubernetes"
            echo "  status    - Show deployment status"
            echo "  cleanup   - Remove deployment from Kubernetes"
            echo "  redeploy  - Cleanup and redeploy"
            echo ""
            echo "Environment variables:"
            echo "  NAMESPACE - Kubernetes namespace (default: default)"
            echo "  IMAGE_TAG - Docker image tag (default: latest)"
            echo "  REGISTRY  - Docker registry (optional)"
            exit 1
            ;;
    esac
}

main "$@"