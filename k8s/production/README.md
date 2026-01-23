# Production Kubernetes Deployment

This directory contains production-ready Kubernetes manifests for deploying the eco-policy-agent.

## Architecture

```
                          ┌─────────────────┐
                          │   Ingress       │
                          │   (NGINX)        │
                          └────────┬─────────┘
                                   │
                          ┌────────▼─────────┐
                          │   Service        │
                          │   (ClusterIP)    │
                          └────────┬─────────┘
                                   │
                    ┌──────────────┼──────────────┐
                    │              │              │
              ┌─────▼─────┐ ┌─────▼─────┐ ┌─────▼─────┐
              │  Pod 1    │ │  Pod 2    │ │  Pod 3    │
              │ (Replica) │ │ (Replica) │ │ (Replica) │
              └─────┬─────┘ └─────┬─────┘ └─────┬─────┘
                    │              │              │
                    └──────────────┼──────────────┘
                                   │
                          ┌────────▼─────────┐
                          │  PVC (Storage)   │
                          │  (Vector DB)     │
                          └──────────────────┘
```

## Components

### Files

1. **deployment.yaml** - Main deployment configuration
   - Namespace
   - ConfigMap
   - Secret
   - Deployment with:
     - Rolling update strategy
     - Resource limits
     - Probes (liveness, readiness, startup)
     - Pod anti-affinity
   - Service
   - PersistentVolumeClaim
   - HorizontalPodAutoscaler
   - PodDisruptionBudget
   - NetworkPolicy
   - ServiceAccount

2. **ingress.yaml** - Ingress configuration
   - TLS/HTTPS setup
   - Rate limiting
   - Proxy configuration
   - Custom timeouts

3. **service-monitor.yaml** - Prometheus monitoring
   - ServiceMonitor for metrics scraping
   - Prometheus alerting rules
   - Performance and resource alerts

## Deployment Guide

### Prerequisites

1. Kubernetes cluster (v1.24+)
2. kubectl configured
3. Ingress controller (NGINX recommended)
4. Cert-manager for TLS certificates
5. Prometheus Operator for monitoring

### Step 1: Build and Push Image

```bash
# Build image
docker build -t your-registry/eco-policy-agent:latest .

# Push to registry
docker push your-registry/eco-policy-agent:latest
```

### Step 2: Update Image in Deployment

Edit `deployment.yaml` and update the image:
```yaml
image: your-registry/eco-policy-agent:latest
```

### Step 3: Create Secrets

```bash
# Create TLS secret (if not using cert-manager)
kubectl create secret tls eco-policy-agent-tls \
  --cert=path/to/tls.crt \
  --key=path/to/tls.key \
  -n eco-policy-agent

# Create application secrets
kubectl create secret generic eco-policy-agent-secrets \
  --from-literal=API_KEY=your-api-key \
  -n eco-policy-agent
```

### Step 4: Deploy

```bash
# Apply all manifests
kubectl apply -f k8s/production/

# Verify deployment
kubectl get pods -n eco-policy-agent
kubectl get svc -n eco-policy-agent
```

### Step 5: Verify

```bash
# Check pod status
kubectl get pods -n eco-policy-agent -w

# Check logs
kubectl logs -f deployment/eco-policy-agent-api -n eco-policy-agent

# Port forward for testing
kubectl port-forward svc/eco-policy-agent-service 8080:80 -n eco-policy-agent

# Test health endpoint
curl http://localhost:8080/health
```

## Configuration

### Resource Limits

Default资源配置:
- **Requests**: 500m CPU, 1Gi RAM
- **Limits**: 2000m CPU, 4Gi RAM

Adjust based on your workload:
```yaml
resources:
  requests:
    cpu: 1000m      # Adjust
    memory: 2Gi     # Adjust
  limits:
    cpu: 4000m      # Adjust
    memory: 8Gi     # Adjust
```

### Autoscaling

HPA Configuration:
- **Min Replicas**: 3
- **Max Replicas**: 10
- **Target CPU**: 70%
- **Target Memory**: 80%

Adjust in `deployment.yaml`:
```yaml
minReplicas: 5     # Adjust minimum
maxReplicas: 20    # Adjust maximum
```

### Storage

PVC Configuration:
- **Size**: 50Gi
- **Storage Class**: fast-ssd

Adjust based on your data:
```yaml
resources:
  requests:
    storage: 100Gi  # Adjust size
storageClassName: your-storage-class  # Adjust class
```

## Scaling

### Horizontal Scaling

Automatic via HPA:
```bash
# Manual scale
kubectl scale deployment/eco-policy-agent-api --replicas=5 -n eco-policy-agent
```

### Vertical Scaling

Update resource limits in deployment.yaml:
```yaml
resources:
  requests:
    cpu: 2000m   # Increase CPU
    memory: 4Gi  # Increase memory
```

## Monitoring

### Metrics

Metrics available at `/metrics` endpoint:
- Query latency
- Cache hit rate
- Error rate
- Memory usage
- CPU usage

### Alerts

Configured alerts:
- HighQueryLatency (P95 > 1s)
- HighErrorRate (> 0.1 errors/sec)
- LowCacheHitRate (< 30%)
- HighMemoryUsage (> 3.5GB)
- HighCPUUsage (> 80%)

### Viewing Metrics

```bash
# Port forward to Prometheus
kubectl port-forward svc/prometheus-k8s 9090:9090 -n monitoring

# Access at http://localhost:9090
```

## Troubleshooting

### Pod Not Starting

```bash
# Check pod status
kubectl describe pod <pod-name> -n eco-policy-agent

# Check logs
kubectl logs <pod-name> -n eco-policy-agent

# Common issues:
# - Image pull errors: Check image name and registry access
# - Resource limits: Check available resources
# - Config errors: Verify ConfigMap and Secret
```

### High Memory Usage

```bash
# Check memory usage
kubectl top pods -n eco-policy-agent

# Options:
# 1. Increase memory limits
# 2. Reduce batch size
# 3. Scale horizontally
```

### Slow Queries

```bash
# Check metrics
curl http://localhost:8080/metrics | grep rag_query_duration

# Options:
# 1. Check cache hit rate
# 2. Increase replicas
# 3. Enable query optimization
```

## Upgrading

### Rolling Update

```bash
# Update image
kubectl set image deployment/eco-policy-agent-api \
  api=your-registry/eco-policy-agent:v1.1.0 \
  -n eco-policy-agent

# Watch rollout
kubectl rollout status deployment/eco-policy-agent-api -n eco-policy-agent
```

### Rollback

```bash
# Rollback to previous version
kubectl rollout undo deployment/eco-policy-agent-api -n eco-policy-agent

# Rollback to specific revision
kubectl rollout undo deployment/eco-policy-agent-api --to-revision=2 -n eco-policy-agent
```

## Maintenance

### Drain Node for Maintenance

```bash
# Cordon and drain node
kubectl cordon <node-name>
kubectl drain <node-name> --ignore-daemonsets --delete-emptydir-data

# Pods will be rescheduled on other nodes
```

### Backup Data

```bash
# Backup PVC
kubectl exec -it deployment/eco-policy-agent-api -n eco-policy-agent -- tar czf /tmp/backup.tar.gz /data

# Copy backup locally
kubectl cp eco-policy-agent/<pod-name>:/tmp/backup.tar.gz ./backup.tar.gz -n eco-policy-agent
```

## Security

### Network Policy

The NetworkPolicy restricts:
- Ingress: Only from ingress controller and same namespace
- Egress: HTTPS to external APIs, DNS to kube-system

### Pod Security

- Non-root user (UID 1000)
- Read-only root filesystem (add if needed)
- Security context enforced

### Secrets

- Use Kubernetes secrets for sensitive data
- Enable encryption at rest
- Rotate secrets regularly

## Best Practices

1. **Always test in staging first**
2. **Monitor resource usage**
3. **Set up alerting**
4. **Use rolling updates**
5. **Have rollback plan ready**
6. **Backup data regularly**
7. **Review logs periodically**
8. **Update manifests when needed**
9. **Document custom configurations**
10. **Use GitOps for deployments**

## Support

For issues or questions:
- Check logs: `kubectl logs -f deployment/eco-policy-agent-api -n eco-policy-agent`
- Check events: `kubectl get events -n eco-policy-agent --sort-by='.lastTimestamp'`
- Check metrics: Access Prometheus dashboard
- Review alerts: Check AlertManager
