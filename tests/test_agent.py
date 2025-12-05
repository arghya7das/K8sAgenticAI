"""Tests for the main AI agent"""

import pytest
import json
from unittest.mock import Mock, patch, MagicMock
from agent.core.agent import K8sAIAgent
from agent.core.llm import LLMManager


class TestK8sAIAgent:
    """Test cases for the main AI agent"""
    
    @pytest.fixture
    def mock_llm_manager(self):
        """Mock LLM manager"""
        mock = Mock(spec=LLMManager)
        mock.analyze_issue.return_value = {
            "issue_type": "CrashLoopBackOff",
            "root_cause": "Container fails to start",
            "severity": "high",
            "explanation": "Pod is in CrashLoopBackOff state",
            "confidence": 0.9
        }
        mock.recommend_actions.return_value = [
            {
                "action": "restart_pod",
                "description": "Restart the failing pod",
                "safe": True,
                "parameters": {},
                "priority": 1
            }
        ]
        return mock
    
    @pytest.fixture
    def mock_issue_detector(self):
        """Mock issue detector"""
        mock = Mock()
        mock.detect_issues.return_value = [
            {
                "type": "container_issue",
                "severity": "high",
                "pod_name": "test-pod",
                "namespace": "default",
                "reason": "CrashLoopBackOff",
                "auto_fix": True
            }
        ]
        return mock
    
    @pytest.fixture
    def agent(self, mock_llm_manager, mock_issue_detector):
        """Create agent with mocked dependencies"""
        with patch('agent.core.agent.LLMManager', return_value=mock_llm_manager), \
             patch('agent.core.agent.IssueDetector', return_value=mock_issue_detector):
            return K8sAIAgent()
    
    def test_investigate_issue_success(self, agent):
        """Test successful issue investigation"""
        with patch.object(agent.agent_executor, 'invoke') as mock_invoke:
            mock_invoke.return_value = {
                "output": "Pod is failing due to CrashLoopBackOff. Recommended action: restart pod."
            }
            
            result = agent.investigate_issue("Why is my pod failing?")
            
            assert result["status"] == "success"
            assert result["query"] == "Why is my pod failing?"
            assert "CrashLoopBackOff" in result["response"]
            mock_invoke.assert_called_once()
    
    def test_investigate_issue_failure(self, agent):
        """Test failed issue investigation"""
        with patch.object(agent.agent_executor, 'invoke') as mock_invoke:
            mock_invoke.side_effect = Exception("LLM connection failed")
            
            result = agent.investigate_issue("Why is my pod failing?")
            
            assert result["status"] == "error"
            assert "LLM connection failed" in result["error"]
    
    def test_analyze_pod_failure(self, agent, mock_llm_manager):
        """Test pod failure analysis"""
        with patch.object(agent, '_gather_pod_context') as mock_gather:
            mock_gather.return_value = {
                "pod_name": "test-pod",
                "namespace": "default",
                "pod_info": {"status": "CrashLoopBackOff"},
                "logs": "Error: failed to start",
                "events": []
            }
            
            with patch.object(agent, '_execute_safe_actions') as mock_execute:
                mock_execute.return_value = [
                    {"action": "restart_pod", "status": "success"}
                ]
                
                result = agent.analyze_pod_failure("test-pod", "default")
                
                assert result["pod_name"] == "test-pod"
                assert result["namespace"] == "default"
                assert result["analysis"]["issue_type"] == "CrashLoopBackOff"
                assert len(result["recommendations"]) == 1
                assert len(result["actions_taken"]) == 1
    
    def test_get_cluster_health(self, agent):
        """Test cluster health check"""
        with patch.object(agent, 'investigate_issue') as mock_investigate:
            mock_investigate.return_value = {
                "status": "success",
                "response": "Cluster is healthy with 5 running pods"
            }
            
            result = agent.get_cluster_health()
            
            assert result["status"] == "success"
            assert "healthy" in result["response"]
    
    def test_auto_heal_cluster_disabled(self, agent):
        """Test auto-heal when disabled"""
        with patch('agent.config.AUTO_HEAL_ENABLED', False):
            result = agent.auto_heal_cluster()
            
            assert result["status"] == "disabled"
            assert "disabled" in result["message"]
    
    def test_auto_heal_cluster_enabled(self, agent, mock_issue_detector):
        """Test auto-heal when enabled"""
        with patch('agent.config.AUTO_HEAL_ENABLED', True):
            with patch.object(agent, 'analyze_pod_failure') as mock_analyze:
                mock_analyze.return_value = {
                    "pod_name": "test-pod",
                    "namespace": "default",
                    "status": "success"
                }
                
                result = agent.auto_heal_cluster()
                
                assert result["status"] == "completed"
                assert result["issues_detected"] == 1
                assert len(result["healing_results"]) == 1
    
    def test_gather_pod_context(self, agent):
        """Test gathering pod context"""
        # Mock the tools
        mock_tools = []
        
        # Mock describe tool
        mock_describe = Mock()
        mock_describe.name = "get_pod_describe"
        mock_describe._run.return_value = '{"name": "test-pod", "status": "Running"}'
        mock_tools.append(mock_describe)
        
        # Mock logs tool
        mock_logs = Mock()
        mock_logs.name = "get_pod_logs"
        mock_logs._run.return_value = "Application started successfully"
        mock_tools.append(mock_logs)
        
        # Mock events tool
        mock_events = Mock()
        mock_events.name = "get_events"
        mock_events._run.return_value = '[]'
        mock_tools.append(mock_events)
        
        # Mock metrics tool
        mock_metrics = Mock()
        mock_metrics.name = "get_metrics"
        mock_metrics._run.return_value = '{"status": "success"}'
        mock_tools.append(mock_metrics)
        
        agent.tools = mock_tools
        
        context = agent._gather_pod_context("test-pod", "default")
        
        assert context["pod_name"] == "test-pod"
        assert context["namespace"] == "default"
        assert "pod_info" in context
        assert "logs" in context
        assert "events" in context
        assert "metrics" in context
    
    def test_execute_safe_actions(self, agent):
        """Test executing safe remediation actions"""
        recommendations = [
            {
                "action": "restart_pod",
                "safe": True,
                "priority": 1,
                "parameters": {}
            },
            {
                "action": "dangerous_action",
                "safe": False,
                "priority": 1,
                "parameters": {}
            }
        ]
        
        # Mock restart tool
        mock_restart = Mock()
        mock_restart.name = "restart_pod"
        mock_restart._run.return_value = "Pod restarted successfully"
        agent.tools = [mock_restart]
        
        actions = agent._execute_safe_actions(recommendations, "test-pod", "default")
        
        # Only safe action should be executed
        assert len(actions) == 1
        assert actions[0]["action"] == "restart_pod"
        assert actions[0]["status"] == "success"


class TestLLMManager:
    """Test cases for LLM manager"""
    
    @pytest.fixture
    def llm_manager(self):
        """Create LLM manager with mocked LLM"""
        with patch('agent.core.llm.OllamaLLM') as mock_llm_class:
            mock_llm = Mock()
            mock_llm_class.return_value = mock_llm
            manager = LLMManager()
            manager.llm = mock_llm
            return manager
    
    def test_analyze_issue(self, llm_manager):
        """Test issue analysis"""
        llm_manager.llm.return_value = '''
        {
            "issue_type": "CrashLoopBackOff",
            "root_cause": "Container startup failure",
            "severity": "high",
            "explanation": "Pod keeps crashing on startup",
            "confidence": 0.9
        }
        '''
        
        context = {
            "pod_status": "CrashLoopBackOff",
            "events": [],
            "logs": "Error: startup failed"
        }
        
        result = llm_manager.analyze_issue(context)
        
        assert result["issue_type"] == "CrashLoopBackOff"
        assert result["severity"] == "high"
        assert result["confidence"] == 0.9
    
    def test_analyze_issue_invalid_json(self, llm_manager):
        """Test analysis with invalid JSON response"""
        llm_manager.llm.return_value = "This is not valid JSON"
        
        context = {"pod_status": "Failed"}
        result = llm_manager.analyze_issue(context)
        
        # Should fallback to default values
        assert result["issue_type"] == "Other"
        assert result["confidence"] == 0.5
    
    def test_recommend_actions(self, llm_manager):
        """Test action recommendations"""
        llm_manager.llm.return_value = '''
        {
            "actions": [
                {
                    "action": "restart_pod",
                    "description": "Restart the failing pod",
                    "safe": true,
                    "parameters": {},
                    "priority": 1
                }
            ]
        }
        '''
        
        analysis = {"issue_type": "CrashLoopBackOff"}
        result = llm_manager.recommend_actions(analysis)
        
        assert len(result) == 1
        assert result[0]["action"] == "restart_pod"
        assert result[0]["safe"] is True
    
    def test_recommend_actions_invalid_json(self, llm_manager):
        """Test recommendations with invalid JSON"""
        llm_manager.llm.return_value = "Invalid response"
        
        analysis = {"issue_type": "Unknown"}
        result = llm_manager.recommend_actions(analysis)
        
        # Should fallback to manual intervention
        assert len(result) == 1
        assert result[0]["action"] == "manual_intervention"