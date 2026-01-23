# Deployment Guide

This guide covers deploying eco-policy-agent to various platforms and environments.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Quick Start (Local)](#quick-start-local)
- [Docker Deployment](#docker-deployment)
- [Kubernetes Deployment](#kubernetes-deployment)
- [Cloud Platforms](#cloud-platforms)
- [Production Considerations](#production-considerations)
- [Monitoring and Maintenance](#monitoring-and-maintenance)

## Prerequisites

### General Requirements
- Python 3.12+
- 2GB RAM minimum (4GB+ recommended)
- 10GB disk space minimum

### For API Server
- FastAPI and uvicorn
- Port 8000 (default) or 8501 for web UI

### For Kubernetes
- kubectl configured
- Kubernetes cluster (v1.24+)
- Ingress controller (optional)

### For Cloud Platforms
- AWS/GCP/Azure account
- CLI tools installed
- Appropriate permissions

## Quick Start (Local)

### Using uv (Recommended)

```bash
# Clone repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Run setup
make setup

# Or run quickstart wizard
make quickstart
```

### Using Docker

```bash
# Build and run with Docker Compose
docker-compose up -d

# Access web UI
open http://localhost:8501
```

## Docker Deployment

### Standard Docker Build

```bash
# Build image
docker build -t eco-policy-agent:latest .

# Run container
docker run -d \
  -p 8501:8501 \
  -v $(pwd)/data:/app/data \
  --name eco-policy-agent \
  eco-policy-agent:latest
```

### Docker Compose (Production)

```yaml
version: '3.8'

services:
  eco-policy-agent:
    build: .
    image: eco-policy-agent:latest
    container_name: eco-policy-agent
    ports:
      - "8501:8501"
      - "8000:8000"
    volumes:
      - ./data:/app/data
      - ./backups:/app/backups
    environment:
      - LOG_LEVEL=INFO
      - ENABLE_CACHE=true
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "scripts/healthcheck.py"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
        reservations:
          cpus: '1'
          memory: 2G
```

### Environment Variables

```bash
# Create .env file
cat > .env << EOF
LOG_LEVEL=INFO
ENABLE_CACHE=true
CHUNK_SIZE=1000
TOP_K=5
ALPHA=0.5
EOF

# Use with Docker
docker run --env-file .env eco-policy-agent:latest
```

## Kubernetes Deployment

### Namespace and ConfigMap

```yaml
# namespace.yaml
apiVersion: v1
kind: Namespace
metadata:
  name: eco-policy-agent
```

```yaml
# configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: eco-policy-agent-config
  namespace: eco-policy-agent
data:
  LOG_LEVEL: "INFO"
  ENABLE_CACHE: "true"
  CHUNK_SIZE: "1000"
  TOP_K: "5"
```

### Secret for API Keys

```yaml
# secret.yaml
apiVersion: v1
kind: Secret
metadata:
  name: eco-policy-agent-secrets
  namespace: eco-policy-agent
type: Opaque
stringData:
  OPENAI_API_KEY: "your-api-key-here"
  ZHIPU_API_KEY: "your-api-key-here"
```

### Deployment

```yaml
# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: eco-policy-agent
  namespace: eco-policy-agent
  labels:
    app: eco-policy-agent
spec:
  replicas: 2
  selector:
    matchLabels:
      app: eco-policy-agent
  template:
    metadata:
      labels:
        app: eco-policy-agent
    spec:
      containers:
      - name: eco-policy-agent
        image: eco-policy-agent:latest
        imagePullPolicy: Always
        ports:
        - containerPort: 8501
          name: web-ui
        - containerPort: 8000
          name: api
        env:
        - name: LOG_LEVEL
          valueFrom:
            configMapKeyRef:
              name: eco-policy-agent-config
              key: LOG_LEVEL
        - name: OPENAI_API_KEY
          valueFrom:
            secretKeyRef:
              name: eco-policy-agent-secrets
              key: OPENAI_API_KEY
        volumeMounts:
        - name: data
          mountPath: /app/data
        - name: backups
          mountPath: /app/backups
        resources:
          requests:
            memory: "2Gi"
            cpu: "1000m"
          limits:
            memory: "4Gi"
            cpu: "2000m"
        livenessProbe:
          exec:
            command:
            - python
            - scripts/healthcheck.py
          initialDelaySeconds: 30
          periodSeconds: 30
        readinessProbe:
          exec:
            command:
            - python
            - scripts/healthcheck.py
          initialDelaySeconds: 10
          periodSeconds: 10
      volumes:
      - name: data
        persistentVolumeClaim:
          claimName: eco-policy-agent-data
      - name: backups
        persistentVolumeClaim:
          claimName: eco-policy-agent-backups
```

### Service

```yaml
# service.yaml
apiVersion: v1
kind: Service
metadata:
  name: eco-policy-agent
  namespace: eco-policy-agent
spec:
  type: ClusterIP
  ports:
  - port: 8501
    targetPort: 8501
    name: web-ui
  - port: 8000
    targetPort: 8000
    name: api
  selector:
    app: eco-policy-agent
```

### Ingress

```yaml
# ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: eco-policy-agent
  namespace: eco-policy-agent
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
spec:
  ingressClassName: nginx
  tls:
  - hosts:
    - eco-policy.example.com
    secretName: eco-policy-agent-tls
  rules:
  - host: eco-policy.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: eco-policy-agent
            port:
              number: 8501
```

### Persistent Volume Claims

```yaml
# pvc.yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: eco-policy-agent-data
  namespace: eco-policy-agent
spec:
  accessModes:
  - ReadWriteOnce
  resources:
    requests:
      storage: 20Gi
  storageClassName: standard
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: eco-policy-agent-backups
  namespace: eco-policy-agent
spec:
  accessModes:
  - ReadWriteOnce
  resources:
    requests:
      storage: 50Gi
  storageClassName: standard
```

### Deploy to Kubernetes

```bash
# Apply all manifests
kubectl apply -f k8s/

# Check status
kubectl get pods -n eco-policy-agent
kubectl get services -n eco-policy-agent

# View logs
kubectl logs -f deployment/eco-policy-agent -n eco-policy-agent

# Port forward for local testing
kubectl port-forward -n eco-policy-agent svc/eco-policy-agent 8501:8501
```

## Cloud Platforms

### AWS ECS

#### Task Definition

```json
{
  "family": "eco-policy-agent",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "2048",
  "memory": "4096",
  "containerDefinitions": [
    {
      "name": "eco-policy-agent",
      "image": "eco-policy-agent:latest",
      "portMappings": [
        {
          "containerPort": 8501,
          "protocol": "tcp"
        }
      ],
      "environment": [
        {
          "name": "LOG_LEVEL",
          "value": "INFO"
        }
      ],
      "secrets": [
        {
          "name": "OPENAI_API_KEY",
          "valueFrom": "arn:aws:secretsmanager:region:account:secret:eco-policy-agent-api-key"
        }
      ],
      "mountPoints": [
        {
          "sourceVolume": "data",
          "containerPath": "/app/data"
        }
      ],
      "healthCheck": {
        "command": ["python", "scripts/healthcheck.py"],
        "interval": 30,
        "timeout": 10,
        "retries": 3
      }
    }
  ],
  "volumes": [
    {
      "name": "data",
      "efsVolumeConfiguration": {
        "fileSystemId": "fs-xxxxxx",
        "rootDirectory": "/eco-policy-agent"
      }
    }
  ]
}
```

#### Deploy to ECS

```bash
# Register task definition
aws ecs register-task-definition --cli-input-json file://task-definition.json

# Create service
aws ecs create-service \
  --cluster eco-policy-agent \
  --service-name eco-policy-agent \
  --task-definition eco-policy-agent \
  --desired-count 2 \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[subnet-xxxx,subnet-yyyy],securityGroups=[sg-xxxx],assignPublicIp=ENABLED}"
```

### Google Cloud Run

```bash
# Build and push image
gcloud builds submit --tag gcr.io/PROJECT_ID/eco-policy-agent

# Deploy to Cloud Run
gcloud run deploy eco-policy-agent \
  --image gcr.io/PROJECT_ID/eco-policy-agent \
  --platform managed \
  --region us-central1 \
  --memory 4Gi \
  --cpu 2 \
  --port 8501 \
  --allow-unauthenticated \
  --set-env-vars LOG_LEVEL=INFO,ENABLE_CACHE=true \
  --set-secrets OPENAI_API_KEY=eco-policy-agent-api-key:latest
```

### Azure Container Instances

```bash
# Create resource group
az group create --name eco-policy-agent-rg --location eastus

# Create container
az container create \
  --resource-group eco-policy-agent-rg \
  --name eco-policy-agent \
  --image eco-policy-agent:latest \
  --cpu 2 \
  --memory 4 \
  --ports 8501 8000 \
  --environment-variables LOG_LEVEL=INFO \
  --secure-environment-variables OPENAI_API_KEY=$OPENAI_API_KEY \
  --azure-file-volume-account-name mystorageaccount \
  --azure-file-volume-share-name eco-policy-data \
  --azure-file-volume-mount-path /app/data
```

### Heroku

```bash
# Create Procfile
echo "web: uv run eco-policy-agent-web" > Procfile

# Deploy
git push heroku main

# Scale up
heroku ps:scale web=1:standard-2x

# Set environment variables
heroku config:set LOG_LEVEL=INFO
heroku config:set OPENAI_API_KEY=your-key
```

## Production Considerations

### Scaling

#### Horizontal Scaling
- Use Kubernetes HPA (Horizontal Pod Autoscaler)
- Configure based on CPU/memory metrics
- Minimum 2 replicas for high availability

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: eco-policy-agent-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: eco-policy-agent
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
```

#### Vertical Scaling
- Increase CPU/memory allocation
- Use larger instance types
- Enable GPU for embedding generation

### Storage

#### Vector Database
- Use managed Vector DB (Pinecone, Weaviate)
- Enable persistence
- Regular backups

#### Document Storage
- Use S3/GCS/Azure Blob for raw documents
- EFS/CFS for shared access
- Lifecycle policies for old data

### Security

#### Network Security
- Use VPC/private networks
- Configure firewall rules
- Enable TLS/SSL

#### Application Security
- Secrets management (Vault, AWS Secrets Manager)
- API authentication (OAuth2, API keys)
- Rate limiting
- Input validation

### Backup and Recovery

#### Automated Backups
```bash
# Cron job for daily backups
0 2 * * * /usr/local/bin/uv run python scripts/backup.py --name "daily_$(date +\%Y\%m\%d)"
```

#### Disaster Recovery
- Multi-region deployment
- Backup retention policy (30 days)
- Regular restore testing

## Monitoring and Maintenance

### Metrics Collection

Enable Prometheus metrics:

```yaml
# ServiceMonitor for Prometheus Operator
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: eco-policy-agent
spec:
  selector:
    matchLabels:
      app: eco-policy-agent
  endpoints:
  - port: api
    path: /metrics
    interval: 30s
```

### Logging

```yaml
# Fluentd configuration
apiVersion: v1
kind: ConfigMap
metadata:
  name: fluentd-config
data:
  fluent.conf: |
    <source>
      @type tail
      path /var/log/containers/eco-policy-agent*.log
      pos_file /var/log/fluentd-eco-policy-agent.pos
      tag eco-policy-agent.*
      <parse>
        @type json
      </parse>
    </source>

    <match eco-policy-agent.**>
      @type elasticsearch
      host elasticsearch
      port 9200
      logstash_format true
      logstash_prefix eco-policy-agent
    </match>
```

### Health Checks

```bash
# Liveness probe
curl http://localhost:8501/healthz

# Readiness probe
curl http://localhost:8501/ready

# Metrics
curl http://localhost:8000/metrics
```

### Updates and Rollbacks

```bash
# Rolling update
kubectl rollout restart deployment/eco-policy-agent -n eco-policy-agent

# Rollback
kubectl rollout undo deployment/eco-policy-agent -n eco-policy-agent

# Check rollout status
kubectl rollout status deployment/eco-policy-agent -n eco-policy-agent
```

## Troubleshooting

### Common Issues

#### High Memory Usage
- Reduce chunk size
- Limit batch processing
- Increase memory limits

#### Slow Queries
- Enable caching
- Reduce top_k value
- Use faster embedding model

#### Indexing Failures
- Check disk space
- Verify file permissions
- Review logs for errors

### Debug Commands

```bash
# Check pod status
kubectl describe pod -n eco-policy-agent

# View logs
kubectl logs -f deployment/eco-policy-agent -n eco-policy-agent

# Execute in container
kubectl exec -it -n eco-policy-agent deployment/eco-policy-agent -- /bin/bash

# Check resources
kubectl top pods -n eco-policy-agent
```

## Support

For additional help:
- [SUPPORT.md](SUPPORT.md) - Troubleshooting guide
- [GitHub Issues](https://github.com/YunfeiZHAO/eco-policy-agent/issues)
- [Discussions](https://github.com/YunfeiZHAO/eco-policy-agent/discussions)
