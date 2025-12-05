"""Tests for monitoring components"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from kubernetes import client
from agent.monitoring.detector import IssueDetector
from agent.monitoring.collector import MetricsCollector, LogsCollector, DataCollector


class TestIssueDetector:
    """Test cases for issue detection"""
    
    @pytest.fixture
    def mock_k8s_client(self):
        """Mock Kubernetes client"""
        with patch('kubernetes.config.load_incluster_config'), \
             patch('kubernetes.client.CoreV1Api') as mock_v1, \
             patch('kubernetes.client.AppsV1Api') as mock_apps:
            yield mock_v1, mock_apps
    
    @pytest.fixture
    def detector(self, mock_k8s_client):
        """Create issue detector with mocked client"""
        return IssueDetector()
    
    def test_detect_pod_issues_crash_loop(self, detector, mock_k8s_client):
        """Test detection of CrashLoopBackOff"""
        mock_v1, _ = mock_k8s_client
        
        # Mock pod with CrashLoopBackOff
        mock_pod = Mock()
        mock_pod.metadata.name = "failing-pod"
        mock_pod.status.phase = "Running"
        
        # Mock container status
        mock_container = Mock()
        mock_container.name = "app"
        mock_container.restart_count = 3
        mock_container.state.waiting = Mock()
        mock_container.state.waiting.reason = "CrashLoopBackOff"
        mock_container.state.waiting.message = "Back-off restarting failed container"
        mock_container.state.running = None
        mock_container.state.terminated = None
        
        mock_pod.status.container_statuses = [mock_container]
        
        mock_pods_list = Mock()
        mock_pods_list.items = [mock_pod]
        mock_v1.return_value.list_namespaced_pod.return_value = mock_pods_list
        
        issues = detector._check_pod_issues("default")
        
        assert len(issues) == 1
        assert issues[0]["type"] == "container_issue"
        assert issues[0]["reason"] == "CrashLoopBackOff"
        assert issues[0]["pod_name"] == "failing-pod"
        assert issues[0]["severity"] == "high"
    
    def test_detect_pod_issues_high_restart_count(self, detector, mock_k8s_client):
        """Test detection of high restart count"""
        mock_v1, _ = mock_k8s_client
        
        # Mock pod with high restart count
        mock_pod = Mock()
        mock_pod.metadata.name = "restarting-pod"
        mock_pod.status.phase = "Running"
        
        mock_container = Mock()
        mock_container.name = "app"
        mock_container.restart_count = 10  # High restart count
        mock_container.state.running = Mock()
        mock_container.state.waiting = None
        mock_container.state.terminated = None
        
        mock_pod.status.container_statuses = [mock_container]
        
        mock_pods_list = Mock()
        mock_pods_list.items = [mock_pod]
        mock_v1.return_value.list_namespaced_pod.return_value = mock_pods_list
        
        issues = detector._check_pod_issues("default")
        
        assert len(issues) == 1
        assert issues[0]["type"] == "high_restart_count"
        assert issues[0]["restart_count"] == 10
        assert issues[0]["severity"] == "medium"
    
    def test_detect_deployment_issues_not_ready(self, detector, mock_k8s_client):
        """Test detection of deployment not ready"""
        _, mock_apps = mock_k8s_client
        
        # Mock deployment with insufficient ready replicas
        mock_deployment = Mock()
        mock_deployment.metadata.name = "test-deployment"
        mock_deployment.spec.replicas = 3
        mock_deployment.status.ready_replicas = 1  # Not all ready
        mock_deployment.status.available_replicas = 1
        mock_deployment.status.conditions = []
        
        mock_deployments_list = Mock()
        mock_deployments_list.items = [mock_deployment]
        mock_apps.return_value.list_namespaced_deployment.return_value = mock_deployments_list
        
        issues = detector._check_deployment_issues("default")
        
        assert len(issues) == 1
        assert issues[0]["type"] == "deployment_not_ready"
        assert issues[0]["deployment_name"] == "test-deployment"
        assert issues[0]["desired_replicas"] == 3
        assert issues[0]["ready_replicas"] == 1
    
    def test_detect_node_issues_not_ready(self, detector, mock_k8s_client):
        """Test detection of node not ready"""
        mock_v1, _ = mock_k8s_client
        
        # Mock node with Ready=False condition
        mock_node = Mock()
        mock_node.metadata.name = "node-1"
        
        mock_condition = Mock()
        mock_condition.type = "Ready"
        mock_condition.status = "False"
        mock_condition.reason = "NetworkUnavailable"
        mock_condition.message = "Network is not ready"
        
        mock_node.status.conditions = [mock_condition]
        mock_node.status.capacity = {}
        mock_node.status.allocatable = {}
        
        mock_nodes_list = Mock()
        mock_nodes_list.items = [mock_node]
        mock_v1.return_value.list_node.return_value = mock_nodes_list
        
        issues = detector._check_node_issues()
        
        assert len(issues) == 1
        assert issues[0]["type"] == "node_not_ready"
        assert issues[0]["node_name"] == "node-1"
        assert issues[0]["severity"] == "critical"
    
    def test_detect_node_pressure(self, detector, mock_k8s_client):
        """Test detection of node pressure"""
        mock_v1, _ = mock_k8s_client
        
        # Mock node with memory pressure
        mock_node = Mock()
        mock_node.metadata.name = "node-1"
        
        mock_ready_condition = Mock()
        mock_ready_condition.type = "Ready"
        mock_ready_condition.status = "True"
        
        mock_pressure_condition = Mock()
        mock_pressure_condition.type = "MemoryPressure"
        mock_pressure_condition.status = "True"
        mock_pressure_condition.reason = "KubeletHasInsufficientMemory"
        mock_pressure_condition.message = "kubelet has insufficient memory available"
        
        mock_node.status.conditions = [mock_ready_condition, mock_pressure_condition]
        mock_node.status.capacity = {}
        mock_node.status.allocatable = {}
        
        mock_nodes_list = Mock()
        mock_nodes_list.items = [mock_node]
        mock_v1.return_value.list_node.return_value = mock_nodes_list
        
        issues = detector._check_node_issues()
        
        assert len(issues) == 1
        assert issues[0]["type"] == "node_pressure"
        assert issues[0]["pressure_type"] == "MemoryPressure"
        assert issues[0]["severity"] == "high"
    
    def test_check_events_for_issues(self, detector, mock_k8s_client):
        """Test checking events for issues"""
        mock_v1, _ = mock_k8s_client
        
        # Mock warning event
        mock_event = Mock()
        mock_event.type = "Warning"
        mock_event.reason = "FailedScheduling"
        mock_event.message = "0/3 nodes are available"
        mock_event.namespace = "default"
        mock_event.involved_object.kind = "Pod"
        mock_event.involved_object.name = "test-pod"
        mock_event.first_timestamp = "2023-01-01T00:00:00Z"
        
        mock_events_list = Mock()
        mock_events_list.items = [mock_event]
        mock_v1.return_value.list_namespaced_event.return_value = mock_events_list
        
        issues = detector.check_events_for_issues("default")
        
        assert len(issues) == 1
        assert issues[0]["type"] == "event_warning"
        assert issues[0]["reason"] == "FailedScheduling"
        assert issues[0]["severity"] == "high"  # FailedScheduling is high severity


class TestMetricsCollector:
    """Test cases for metrics collection"""
    
    @pytest.fixture
    def collector(self):
        """Create metrics collector"""
        return MetricsCollector("http://test-prometheus:9090")
    
    @patch('requests.get')
    def test_get_pod_cpu_usage_success(self, mock_get, collector):
        """Test successful CPU usage retrieval"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {
                "result": [
                    {
                        "metric": {"pod": "test-pod"},
                        "value": [1640995200, "0.5"]
                    }
                ]
            }
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        result = collector.get_pod_cpu_usage("test-pod", "default")
        
        assert result["status"] == "success"
        assert len(result["result"]) == 1
        mock_get.assert_called_once()
    
    @patch('requests.get')
    def test_get_cluster_overview_success(self, mock_get, collector):
        """Test successful cluster overview retrieval"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {
                "result": [
                    {
                        "metric": {},
                        "value": [1640995200, "10"]
                    }
                ]
            }
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        result = collector.get_cluster_overview()
        
        assert "total_pods" in result
        assert "running_pods" in result
        assert "cluster_cpu_usage" in result
        # Should make multiple calls for different metrics
        assert mock_get.call_count > 1
    
    @patch('requests.get')
    def test_query_prometheus_error(self, mock_get, collector):
        """Test Prometheus query error"""
        mock_get.side_effect = Exception("Connection refused")
        
        result = collector._query_prometheus("test_query")
        
        assert result["status"] == "error"
        assert "Connection refused" in result["error"]


class TestLogsCollector:
    """Test cases for logs collection"""
    
    @pytest.fixture
    def collector(self):
        """Create logs collector"""
        return LogsCollector("http://test-loki:3100")
    
    @patch('requests.get')
    def test_get_pod_logs_success(self, mock_get, collector):
        """Test successful pod logs retrieval"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {
                "result": [
                    {
                        "stream": {"pod": "test-pod"},
                        "values": [
                            ["1640995200000000000", "Application started"],
                            ["1640995201000000000", "Ready to serve requests"]
                        ]
                    }
                ]
            }
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        result = collector.get_pod_logs("test-pod", "default")
        
        assert result["status"] == "success"
        assert len(result["result"]) == 1
        mock_get.assert_called_once()
    
    @patch('requests.get')
    def test_get_error_logs_success(self, mock_get, collector):
        """Test successful error logs retrieval"""
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {
                "result": [
                    {
                        "stream": {"namespace": "default"},
                        "values": [
                            ["1640995200000000000", "ERROR: Database connection failed"]
                        ]
                    }
                ]
            }
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        result = collector.get_error_logs("default")
        
        assert result["status"] == "success"
        # Should use regex filter for errors
        call_args = mock_get.call_args
        assert "error|exception|failed|fatal" in call_args[1]["params"]["query"]
    
    @patch('requests.get')
    def test_query_loki_error(self, mock_get, collector):
        """Test Loki query error"""
        mock_get.side_effect = Exception("Service unavailable")
        
        result = collector._query_loki("test_query")
        
        assert result["status"] == "error"
        assert "Service unavailable" in result["error"]


class TestDataCollector:
    """Test cases for data collector"""
    
    @pytest.fixture
    def collector(self):
        """Create data collector with mocked dependencies"""
        with patch('agent.monitoring.collector.MetricsCollector') as mock_metrics, \
             patch('agent.monitoring.collector.LogsCollector') as mock_logs:
            collector = DataCollector()
            collector.metrics_collector = mock_metrics.return_value
            collector.logs_collector = mock_logs.return_value
            return collector
    
    def test_collect_pod_data_success(self, collector):
        """Test successful pod data collection"""
        # Mock metrics responses
        collector.metrics_collector.get_pod_cpu_usage.return_value = {
            "status": "success", "result": []
        }
        collector.metrics_collector.get_pod_memory_usage.return_value = {
            "status": "success", "result": []
        }
        
        # Mock logs responses
        collector.logs_collector.get_pod_logs.return_value = {
            "status": "success", "result": []
        }
        collector.logs_collector.get_error_logs.return_value = {
            "status": "success", "result": []
        }
        
        result = collector.collect_pod_data("test-pod", "default")
        
        assert result["pod_name"] == "test-pod"
        assert result["namespace"] == "default"
        assert "metrics" in result
        assert "logs" in result
        assert "timestamp" in result
    
    def test_collect_pod_data_metrics_error(self, collector):
        """Test pod data collection with metrics error"""
        # Mock metrics error
        collector.metrics_collector.get_pod_cpu_usage.side_effect = Exception("Metrics unavailable")
        
        # Mock successful logs
        collector.logs_collector.get_pod_logs.return_value = {
            "status": "success", "result": []
        }
        collector.logs_collector.get_error_logs.return_value = {
            "status": "success", "result": []
        }
        
        result = collector.collect_pod_data("test-pod", "default")
        
        assert "metrics_error" in result
        assert "Metrics unavailable" in result["metrics_error"]
        assert "logs" in result  # Logs should still work
    
    def test_collect_cluster_data_success(self, collector):
        """Test successful cluster data collection"""
        # Mock metrics responses
        collector.metrics_collector.get_cluster_overview.return_value = {
            "total_pods": {"status": "success", "result": []}
        }
        collector.metrics_collector.get_node_metrics.return_value = {
            "cpu_usage": {"status": "success", "result": []}
        }
        
        # Mock logs response
        collector.logs_collector.get_error_logs.return_value = {
            "status": "success", "result": []
        }
        
        result = collector.collect_cluster_data()
        
        assert "cluster_metrics" in result
        assert "node_metrics" in result
        assert "recent_errors" in result
        assert "timestamp" in result