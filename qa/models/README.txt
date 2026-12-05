Download MediaPipe's official face landmarker model into this folder as face_landmarker.task (about 4 MB). Do not commit the .task file.

  curl -L -o qa/models/face_landmarker.task \
    https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task

Or put the file anywhere and set the FACE_LANDMARKER_TASK environment variable to its path (or save that path as face_model_path in vendors.yaml and export it before running a face script).

This URL is Google's official public MediaPipe model storage. Without the file, or without a required Python package, face scripts print NOT RUN and exit 3. A NOT RUN is never a PASS. cuts.py and the audio and cut-pace gates in gates.py do not need the model.
