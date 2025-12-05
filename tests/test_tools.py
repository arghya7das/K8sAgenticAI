"""Tests for Kubernetes tools"""

import pytest
import json
from unittest.mock import Mock, patch, MagicMock
from kubernetes import client
from agent.tools.observability import (
    GetPodLogsTool, GetEventsTool, GetPodDescribeTool, 
    GetDeploymentsTool, GetMetricsTool
)
from agent.tools.remediation import (
    RestartPodTool, ScaleDeploymentTool, PatchDeploymentTool,
    RollbackDeploymentTool, DeletePodTool
)


class TestObservabilityTools:
    """Test cases for observability tools"""
    
    @pytest.fixture
    def mock_k8s_client(self):
        """Mock Kubernetes client"""
        with patch('kubernetes.config.load_incluster_config'), \
             patch('kubernetes.client.CoreV1Api') as mock_v1, \
             patch('kubernetes.client.AppsV1Api') as mock_apps:
            yield mock_v1, mock_apps
    
    def test_get_pod_logs_success(self, mock_k8s_client):
        """Test successful pod log retrieval"""
        mock_v1, _ = mock_k8s_client
        mock_v1.return_value.read_namespaced_pod_log.return_value = "Application started\nReady to serve"
        
        tool = GetPodLogsTool()
        result = tool._run("test-pod", "default", 10)
        
        assert "Application started" in result
        mock_v1.return_value.read_namespaced_pod_log.assert_called_once_with(
            name="test-pod", namespace="default", tail_lines=10
        )
    
    def test_get_pod_logs_error(self, mock_k8s_client):
        """Test pod log retrieval error"""
        mock_v1, _ = mock_k8s_client
        mock_v1.return_value.read_namespaced_pod_log.side_effect = Exception("Pod not found")
        
        tool = GetPodLogsTool()
        result = tool._run("nonexistent-pod", "default", 10)
        
        assert "Error retrieving logs" in result
        assert "Pod not found" in result
    
    def test_get_events_success(self, mock_k8s_client):
        """Test successful event retrieval"""
        mock_v1, _ = mock_k8s_client
        
        # Mock event object
        mock_event = Mock()
        mock_event.type = "Warning"
        mock_event.reason = "FailedScheduling"
        mock_event.message = "No nodes available"
        mock_event.involved_object.kind = "Pod"
        mock_event.involved_object.name = "test-pod"
        mock_event.first_timestamp = "2023-01-01T00:00:00Z"
        
        mock_events_list = Mock()
        mock_events_list.items = [mock_event]
        mock_v1.return_value.list_namespaced_event.return_value = mock_events_list
        
        tool = GetEventsTool()
        result = tool._run("default", "")
        
        events = json.loads(result)
        assert len(events) == 1
        assert events[0]["type"] == "Warning"
        assert events[0]["reason"] == "FailedScheduling"
    
    def test_get_pod_describe_success(self, mock_k8s_client):
        """Test successful pod description"""
        mock_v1, _ = mock_k8s_client
        
        # Mock pod object
        mock_pod = Mock()
        mock_pod.metadata.name = "test-pod"
        mock_pod.metadata.namespace = "default"
        mock_pod.status.phase = "Running"
        mock_pod.spec.node_name = "node-1"
        
        # Mock container status
        mock_container = Mock()
        mock_container.name = "app"
        mock_container.ready = True
        mock_container.restart_count = 0
        mock_container.image = "nginx:latest"
        mock_container.state.running = Mock()
        mock_container.state.waiting = None
        mock_container.state.terminated = None
        
        mock_pod.status.container_statuses = [mock_container]
        mock_pod.status.conditions = []
        
        mock_v1.return_value.read_namespaced_pod.return_value = mock_pod
        
        tool = GetPodDescribeTool()
        result = tool._run("test-pod", "default")
        
        pod_info = json.loads(result)
        assert pod_info["name"] == "test-pod"
        assert pod_info["status"] == "Running"
        assert len(pod_info["containers"]) == 1
        assert pod_info["containers"][0]["name"] == "app"
    
    def test_get_deployments_success(self, mock_k8s_client):
        """Test successful deployment listing"""
        _, mock_apps = mock_k8s_client
        
        # Mock deployment object
        mock_deployment = Mock()
        mock_deployment.metadata.name = "test-deployment"
        mock_deployment.metadata.namespace = "default"
        mock_deployment.spec.replicas = 3
        mock_deployment.status.ready_replicas = 3
        mock_deployment.status.available_replicas = 3
        
        # Mock container spec
        mock_container = Mock()
        mock_container.image = "nginx:latest"
        mock_deployment.spec.template.spec.containers = [mock_container]
        
        mock_deployments_list = Mock()
        mock_deployments_list.items = [mock_deployment]
        mock_apps.return_value.list_namespaced_deployment.return_value = mock_deployments_list
        
        tool = GetDeploymentsTool()
        result = tool._run("default")
        
        deployments = json.loads(result)
        assert len(deployments) == 1
        assert deployments[0]["name"] == "test-deployment"
        assert deployments[0]["replicas"] == 3
    
    @patch('requests.get')
    def test_get_metrics_success(self, mock_get):
        """Test successful metrics retrieval"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {
                "result": [
                    {
                        "metric": {"__name__": "cpu_usage"},
                        "value": [1640995200, "0.5"]
                    }
                ]
            }
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        tool = GetMetricsTool()
        result = tool._run("cpu_usage", "5m")
        
        metrics = json.loads(result)
        assert len(metrics) == 1
        assert metrics[0]["metric"]["__name__"] == "cpu_usage"
    
    @patch('requests.get')
    def test_get_metrics_error(self, mock_get):
        """Test metrics retrieval error"""
        mock_get.side_effect = Exception("Connection failed")
        
        tool = GetMetricsTool()
        result = tool._run("cpu_usage", "5m")
        
        assert "Error querying metrics" in result
        assert "Connection failed" in result


class TestRemediationTools:
    """Test cases for remediation tools"""
    
    @pytest.fixture
    def mock_k8s_client(self):
        """Mock Kubernetes client"""
        with patch('kubernetes.config.load_incluster_config'), \
             patch('kubernetes.client.CoreV1Api') as mock_v1, \
             patch('kubernetes.client.AppsV1Api') as mock_apps:
            yield mock_v1, mock_apps
    
    def test_restart_pod_success(self, mock_k8s_client):
        """Test successful pod restart"""
        mock_v1, _ = mock_k8s_client
        
        with patch('agent.config.AUTO_HEAL_ENABLED', True):
            tool = RestartPodTool()
            result = tool._run("test-pod", "default")
            
            assert "restarted" in result
            mock_v1.return_value.delete_namespaced_pod.assert_called_once_with(
                name="test-pod", namespace="default"
            )
    
    def test_restart_pod_disabled(self, mock_k8s_client):
        """Test pod restart when auto-heal is disabled"""
        with patch('agent.config.AUTO_HEAL_ENABLED', False):
            tool = RestartPodTool()
            result = tool._run("test-pod", "default")
            
            assert "disabled" in result
    
    def test_scale_deployment_success(self, mock_k8s_client):
        """Test successful deployment scaling"""
        _, mock_apps = mock_k8s_client
        
        with patch('agent.config.AUTO_HEAL_ENABLED', True), \
             patch('agent.config.SAFE_MODE', False):
            tool = ScaleDeploymentTool()
            result = tool._run("test-deployment", 5, "default")
            
            assert "scaled to 5 replicas" in result
            mock_apps.return_value.patch_namespaced_deployment_scale.assert_called_once()
    
    def test_scale_deployment_safe_mode_limit(self, mock_k8s_client):
        """Test deployment scaling with safe mode limit"""
        with patch('agent.config.AUTO_HEAL_ENABLED', True), \
             patch('agent.config.SAFE_MODE', True):
            tool = ScaleDeploymentTool()
            result = tool._run("test-deployment", 15, "default")
            
            assert "Safe mode" in result
            assert "more than 10 replicas" in result
    
    def test_patch_deployment_success(self, mock_k8s_client):
        """Test successful deployment patching"""
        _, mock_apps = mock_k8s_client
        
        patch_data = {
            "spec": {
                "template": {
                    "spec": {
                        "containers": [{
                            "name": "app",
                            "resources": {
                                "limits": {"memory": "512Mi"}
                            }
                        }]
                    }
                }
            }
        }
        
        with patch('agent.config.AUTO_HEAL_ENABLED', True), \
             patch('agent.config.SAFE_MODE', False):
            tool = PatchDeploymentTool()
            result = tool._run("test-deployment", patch_data, "default")
            
            assert "patched successfully" in result
            mock_apps.return_value.patch_namespaced_deployment.assert_called_once()
    
    def test_patch_deployment_safe_mode_memory_limit(self, mock_k8s_client):
        """Test deployment patching with safe mode memory limit"""
        patch_data = {
            "spec": {
                "template": {
                    "spec": {
                        "containers": [{
                            "name": "app",
                            "resources": {
                                "limits": {"memory": "16Gi"}  # Too high
                            }
                        }]
                    }
                }
            }
        }
        
        with patch('agent.config.AUTO_HEAL_ENABLED', True), \
             patch('agent.config.SAFE_MODE', True):
            tool = PatchDeploymentTool()
            result = tool._run("test-deployment", patch_data, "default")
            
            assert "Safe mode" in result
            assert "Memory limit too high" in result
    
    def test_rollback_deployment_success(self, mock_k8s_client):
        """Test successful deployment rollback"""
        _, mock_apps = mock_k8s_client
        
        # Mock deployment object
        mock_deployment = Mock()
        mock_deployment.metadata.annotations = {}
        mock_apps.return_value.read_namespaced_deployment.return_value = mock_deployment
        
        with patch('agent.config.AUTO_HEAL_ENABLED', True):
            tool = RollbackDeploymentTool()
            result = tool._run("test-deployment", "default")
            
            assert "rollback initiated" in result
            mock_apps.return_value.patch_namespaced_deployment.assert_called_once()
    
    def test_delete_pod_success(self, mock_k8s_client):
        """Test successful pod deletion"""
        mock_v1, _ = mock_k8s_client
        
        with patch('agent.config.AUTO_HEAL_ENABLED', True):
            tool = DeletePodTool()
            result = tool._run("test-pod", "default", False)
            
            assert "deleted successfully" in result
            mock_v1.return_value.delete_namespaced_pod.assert_called_once()
    
    def test_delete_pod_force_safe_mode(self, mock_k8s_client):
        """Test force delete blocked by safe mode"""
        with patch('agent.config.AUTO_HEAL_ENABLED', True), \
             patch('agent.config.SAFE_MODE', True):
            tool = DeletePodTool()
            result = tool._run("test-pod", "default", True)
            
            assert "Safe mode" in result
            assert "Force delete not allowed" in result
    
    def test_drain_node_manual_only(self):
        """Test node draining requires manual intervention"""
        tool = DrainNodeTool()
        result = tool._run("node-1", True)
        
        assert "manual intervention" in result
        assert "kubectl drain" in result