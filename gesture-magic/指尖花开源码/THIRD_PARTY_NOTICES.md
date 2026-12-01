# Sources and third-party components

- ParticleGarden by sensen0326: https://github.com/sensen0326/ParticleGarden. Reference implementation of Three.js point particles, flower/core/halo sampling and MediaPipe hand interaction. Original checkout is retained locally in upstream/ParticleGarden. No license file was supplied in the upstream checkout, so that checkout is deliberately not redistributed in the public source package; fetch it from the upstream repository instead and verify its terms before reuse.
- Three.js 0.161.0: https://github.com/mrdoob/three.js. MIT license; included as dist/vendor/THREE-LICENSE.txt.
- MediaPipe Tasks Vision 0.10.21: https://www.npmjs.com/package/@mediapipe/tasks-vision. Apache-2.0.
- Hand Landmarker float16 model v1, downloaded from Google's official MediaPipe model storage: https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task. MediaPipe source and licensing: https://github.com/google-ai-edge/mediapipe.

The adapted interface, layered bud-to-bloom geometry, shaders and single-hand integration live in dist/. No camera imagery is saved or transmitted by this implementation.
