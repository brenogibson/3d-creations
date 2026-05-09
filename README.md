# Store Heatmap — Detecção de Mapa de Calor em Lojas Físicas

Solução end-to-end para gerar **mapas de calor de movimentação de clientes** em lojas físicas
a partir de vídeo de câmeras de segurança, usando visão computacional moderna.

Stack:

- **Detecção de pessoas**: [YOLOv8](https://docs.ultralytics.com/) (classe `person` — COCO id 0).
- **Tracking multi-objeto**: [ByteTrack](https://arxiv.org/abs/2110.06864) (integrado ao Ultralytics).
- **Pós-processamento**: re-linking automático de trajetórias curtas (ID-switch / lost-tracking)
  com critérios espaço-temporais, e filtro de duração mínima.
- **Backend**: FastAPI (upload, processamento assíncrono, endpoints REST).
- **Frontend**: React + Vite + TypeScript. Renderiza o heatmap em Canvas, com sliders em tempo
  real para **intensidade**, **raio/sensibilidade**, **opacidade** e **duração mínima de track**.

## Arquitetura

```
 ┌────────────┐   upload    ┌───────────┐   YOLOv8   ┌────────────┐
 │  Frontend  │ ──────────► │  FastAPI  │ ─────────► │  Detector  │
 │  (Vite +   │             │           │            │  + ByteTrack│
 │   React)   │ ◄───JSON─── │  Worker   │ ◄─ tracks ─┤  (Ultralyt.)│
 └─────┬──────┘             └─────┬─────┘            └─────┬───────┘
       │ Canvas 2D                 │ store                 │
       │ heatmap render            ▼                       ▼
       │                     tracks + frame       post-processing:
       │                     de referência        - merge de tracks curtos
       │                                          - filtro por duração
       │                                          - suavização de trajetória
       ▼
 Sliders (intensidade / raio / opacidade / min-duração)
 recomputam o heatmap **no cliente**, sem reprocessar o vídeo.
```

A escolha de **renderizar no cliente** é deliberada: o backend entrega a lista de pontos
(`foot points` = centro-inferior do bounding box de cada pessoa por frame), e o frontend
aplica kernel gaussiano em canvas. Isso permite **sliders com resposta instantânea** para
intensidade e sensibilidade, sem re-executar o pipeline pesado.

## Estrutura

```
backend/
  app/
    main.py              # FastAPI app
    pipeline/
      detector.py        # YOLOv8 wrapper
      tracker.py         # ByteTrack wrapper (via Ultralytics)
      postprocess.py     # re-linking + filtros
      heatmap.py         # geração server-side (opcional, para export PNG)
      synthetic.py       # gerador de dados demo (sem precisar de vídeo)
    schemas.py
    store.py             # store em memória para jobs
  cli.py                 # processamento offline
  requirements.txt

frontend/
  src/
    App.tsx
    components/
      Uploader.tsx
      ControlsPanel.tsx
      HeatmapCanvas.tsx
    lib/
      heatmap.ts         # render gaussiano em canvas
      api.ts
  package.json
  vite.config.ts

docker-compose.yml
```

## Como rodar

### Modo demo (sem vídeo, sem GPU)

```bash
# backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# frontend (outro terminal)
cd frontend
npm install
npm run dev
# abre em http://localhost:5173
```

Clique em **"Load demo data"** no frontend para carregar tracks sintéticos que simulam
uma loja com três hotspots (entrada, checkout e corredor central). Ajuste os sliders
para ver o heatmap mudar em tempo real.

### Modo produção (com vídeo real)

1. Faça upload de um vídeo MP4 pela UI.
2. O backend baixa o peso `yolov8n.pt` (nano) automaticamente na primeira execução.
3. Aguarde o processamento; a UI faz polling do status.
4. Quando concluído, o heatmap aparece sobre o frame de referência. Ajuste os sliders.

### CLI (batch / offline)

```bash
python -m backend.cli --video store.mp4 --out tracks.json
```

## Pós-processamento (o "fix" de lost-tracking)

O tracker pode quebrar uma trajetória contínua em vários `track_id` distintos quando há
oclusão, re-iluminação ou saída-e-volta do frame. O módulo `postprocess.py` aplica:

1. **Merge espaço-temporal**: duas tracks A e B são unidas se:
   - `gap_frames = start(B) - end(A)` estiver entre 1 e `max_gap` (default 30).
   - distância entre último ponto de A e primeiro de B < `max_distance_px` (default 80).
   - velocidade implícita consistente com a velocidade média de A.
2. **Filtro de duração**: descarta tracks com menos que `min_duration_frames` (configurável
   no slider da UI).
3. **Suavização** (EMA) dos pontos para reduzir ruído do detector.

## Deploy na AWS

Templates CloudFormation prontos em `infra/cloudformation/`:

- `01-network.yaml` — VPC 2-AZ, subnets públicas/privadas, NAT, S3 gateway endpoint, VPC Flow Logs.
- `02-app.yaml` — KMS CMK, S3 (uploads com SSE-KMS + lifecycle de 7 dias, web, logs), Cognito (MFA obrigatório), ECS Fargate + ALB interno atrás do CloudFront (com shared-secret), WAF com AWS managed rules + rate-limit.

Ver `infra/cloudformation/README.md` para comandos `aws cloudformation deploy` e justificativas de segurança/privacidade (criptografia em repouso e em trânsito, least-privilege IAM, retenção curta de vídeos de clientes).

## Notas

- `yolov8n.pt` é usado por padrão. Para mais qualidade em vídeo de baixa resolução,
  troque para `yolov8s.pt` ou `yolov8m.pt` em `backend/app/pipeline/detector.py`.
- O ByteTrack é invocado via `model.track(..., tracker="bytetrack.yaml")` do Ultralytics.
- Para câmeras com perspectiva oblíqua (zenital é o ideal), um passo extra de **homografia**
  para planta baixa pode ser adicionado em `postprocess.py::project_to_floor()` (stub incluso).
