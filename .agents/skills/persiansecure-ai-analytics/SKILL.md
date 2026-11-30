---
name: persiansecure-ai-analytics
description: Develop and evaluate PersianSecure video analytics adapters and rule behavior.
---

Inspect `backend/apps/analytics/detectors.py`, `tasks.py`, and `heatmap.py` to distinguish existing detectors from adapters that need implementation. Verify input format, model availability, inference latency, result schema, and behavior when a model is absent. Use synthetic or authorized samples and validate event deduplication and rule scoping.

References: [OpenCV](https://docs.opencv.org/), [Ultralytics](https://docs.ultralytics.com/), [OpenALPR](https://github.com/openalpr/openalpr), [ONNX Runtime](https://github.com/microsoft/onnxruntime), [PyTorch](https://github.com/pytorch/pytorch), [DeepStream](https://developer.nvidia.com/deepstream-sdk), [Frigate](https://github.com/blakeblackshear/frigate), [Shinobi](https://gitlab.com/Shinobi-Systems/Shinobi).
