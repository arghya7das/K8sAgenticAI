"""FastAPI server for the K8s AI Agent"""

import logging
from typing import Dict, Any, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from agent.core.agent import K8sAIAgent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Kubernetes AI Agent",
    description="Intelligent Kubernetes cluster monitoring and auto-remediation",
    version="1.0.0"
)

# Initialize the AI agent
ai_agent = K8sAIAgent()


class InvestigateRequest(BaseModel):
    query: str
    namespace: Optional[str] = "default"
    context: Optional[Dict[str, Any]] = None


class AnalyzePodRequest(BaseModel):
    pod_name: str
    namespace: str = "default"


class HealRequest(BaseModel):
    pod_name: Optional[str] = None
    namespace: str = "default"
    auto_heal: bool = True


@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "Kubernetes AI Agent",
        "version": "1.0.0"
    }


@app.get("/health")
async def health_check():
    """Detailed health check"""
    try:
        # Test agent functionality
        result = ai_agent.get_cluster_health()
        return {
            "status": "healthy",
            "agent_status": "operational",
            "cluster_accessible": True
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return {
            "status": "unhealthy",
            "agent_status": "error",
            "error": str(e)
        }


@app.post("/investigate")
async def investigate_issue(request: InvestigateRequest):
    """Investigate a Kubernetes issue using AI"""
    try:
        logger.info(f"Investigation request: {request.query}")
        
        result = ai_agent.investigate_issue(
            query=request.query,
            context=request.context
        )
        
        return result
    except Exception as e:
        logger.error(f"Investigation failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/analyze")
async def analyze_pod(request: AnalyzePodRequest):
    """Analyze a specific pod failure"""
    try:
        logger.info(f"Analyzing pod: {request.pod_name} in {request.namespace}")
        
        result = ai_agent.analyze_pod_failure(
            pod_name=request.pod_name,
            namespace=request.namespace
        )
        
        return result
    except Exception as e:
        logger.error(f"Pod analysis failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/cluster/health")
async def get_cluster_health():
    """Get overall cluster health summary"""
    try:
        result = ai_agent.get_cluster_health()
        return result
    except Exception as e:
        logger.error(f"Cluster health check failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/heal")
async def auto_heal_cluster(request: HealRequest):
    """Perform automatic cluster healing"""
    try:
        if request.pod_name:
            # Heal specific pod
            result = ai_agent.analyze_pod_failure(
                pod_name=request.pod_name,
                namespace=request.namespace
            )
        else:
            # Heal entire cluster
            result = ai_agent.auto_heal_cluster()
        
        return result
    except Exception as e:
        logger.error(f"Auto-healing failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/issues")
async def detect_issues(namespace: Optional[str] = None):
    """Detect current issues in the cluster"""
    try:
        issues = ai_agent.issue_detector.detect_issues(namespace=namespace)
        return {
            "status": "success",
            "issues_count": len(issues),
            "issues": issues
        }
    except Exception as e:
        logger.error(f"Issue detection failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/events")
async def get_recent_events(namespace: Optional[str] = None):
    """Get recent Kubernetes events"""
    try:
        events = ai_agent.issue_detector.check_events_for_issues(namespace=namespace)
        return {
            "status": "success",
            "events_count": len(events),
            "events": events
        }
    except Exception as e:
        logger.error(f"Event retrieval failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)