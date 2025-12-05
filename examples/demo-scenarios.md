# Demo Scenarios for K8s AI Agent

## Scenario 1: CrashLoopBackOff Auto-Fix

```bash
# Create failing pod
kubectl run nginx-fail --image=nginx --port=80 --dry-run=client -o yaml | \
  sed 's/runAsNonRoot: true/runAsUser: 0/' | kubectl apply -f -

# Test with CLI
python api/cli.py analyze --pod nginx-fail

# Expected: Auto-fix applied, pod restarted
```

## Scenario 2: OOMKill Resolution

```bash
# Create memory-intensive pod
kubectl run memory-hog --image=progrium/stress --limits=memory=100Mi -- --vm 1 --vm-bytes 200M

# Agent detects OOMKill and increases memory limits
python api/cli.py investigate --query "Why did my pod get killed?"
```

## Scenario 3: Interactive Troubleshooting

```bash
python api/cli.py --interactive

# Sample conversation:
# > What's wrong with my cluster?
# > Fix the resource pressure
# > Show logs for failing pods
```

## Scenario 4: Cluster Health Check

```bash
python api/cli.py health

# Shows overall cluster status, issues, and recommendations
```

## Scenario 5: Auto-Healing

```bash
# Trigger cluster-wide healing
curl -X POST http://localhost:8000/heal

# Returns healing results and actions taken
```