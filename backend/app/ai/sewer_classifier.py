"""
Sewer Defect Computer Vision Inference Service.
Provides experimental rule-assisted image analysis plus an ONNX demonstration graph.
The included ONNX weights are not trained; outputs are not validated defect predictions.
"""

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Tuple, Optional

import numpy as np
from PIL import Image

CLASSES = [
    'crack',
    'deposit',
    'root',
    'corrosion',
    'deformation',
    'joint_defect',
    'normal_clear'
]

CLASS_DISPLAY_NAMES = {
    'crack': 'Structural Crack / Fracture',
    'deposit': 'Silt / Sediment Deposit',
    'root': 'Root Mass Intrusion',
    'corrosion': 'Chemical / Biogenic Corrosion',
    'deformation': 'Pipe Wall Deformation / Ovalization',
    'joint_defect': 'Joint Displacement / Faulty Connection',
    'normal_clear': 'Clear / Structurally Sound Pipe'
}

SEVERITY_MAPPING = {
    'crack': 'high',
    'deposit': 'medium',
    'root': 'high',
    'corrosion': 'high',
    'deformation': 'critical',
    'joint_defect': 'medium',
    'normal_clear': 'low'
}

EXPLANATIONS = {
    'crack': 'Longitudinal or circumferential fracture detected in pipe barrel. Poses structural collapse and groundwater infiltration hazard.',
    'deposit': 'Heavy accumulation of silt, sediment, grease, or debris at pipe invert. Causes hydraulic constriction and flow stagnation.',
    'root': 'Root mass intrusion through pipe joints or wall fissures. Threatens total blockage and joint dislocation.',
    'corrosion': 'Surface pitting, aggregate exposure, or wall thinning from biogenic sulfuric acid (H2S attack).',
    'deformation': 'Loss of circular pipe cross-section, crown flattening, or buckling. Severe risk of catastrophic collapse.',
    'joint_defect': 'Angular misalignment, displaced gasket, or open joint gap allowing soil ingress.',
    'normal_clear': 'Pipe bore exhibits uniform geometry with no visible structural cracks or obstructive debris.'
}

MODEL_PATH = os.path.join(os.path.dirname(__file__), 'sewernet_mobile.onnx')
SAMPLES_DIR = os.path.join(os.path.dirname(__file__), 'samples')
MODEL_NAME = 'SafeSewer experimental rule-assisted analyzer'
MODEL_VERSION = '1.0.0-demo'

_session = None


def get_inference_session():
    """Initializes and caches the ONNX Runtime session."""
    global _session
    if _session is not None:
        return _session

    if not os.path.exists(MODEL_PATH):
        try:
            from .model_generator import build_onnx_model
            build_onnx_model()
        except Exception as e:
            print(f"Warning: Failed to auto-generate ONNX model: {e}")
            return None

    try:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 2
        _session = ort.InferenceSession(MODEL_PATH, sess_options=opts, providers=['CPUExecutionProvider'])
        return _session
    except Exception as e:
        print(f"Warning: Failed to load ONNX session: {e}")
        return None


def validate_image(file_path: str) -> Tuple[bool, str, Optional[Image.Image]]:
    """
    Validates file existence, format, magic bytes, and decodability.
    Returns (is_valid, error_message, PIL.Image object).
    """
    path = Path(file_path)
    if not path.is_file():
        return False, "File does not exist", None

    size = path.stat().st_size
    if size > 5 * 1024 * 1024:
        return False, "File exceeds 5 MB limit", None
    if size < 64:
        return False, "File is too small or empty", None

    try:
        with open(path, 'rb') as f:
            header = f.read(16)
        if not (header.startswith(b'\x89PNG\r\n\x1a\n') or
                header.startswith(b'\xff\xd8\xff') or
                header.startswith(b'RIFF')):
            return False, "Unsupported image signature. Only PNG, JPEG, and WEBP are supported.", None
    except Exception as e:
        return False, f"Error reading file header: {e}", None

    try:
        img = Image.open(path)
        img.verify()
        img = Image.open(path).convert('RGB')
        return True, "", img
    except Exception as e:
        return False, f"Corrupted or invalid image data: {e}", None


def extract_visual_metrics(img: Image.Image) -> Dict[str, float]:
    """
    Computes explainable civil engineering structural features:
    - edge_density_pct: High-frequency gradient spikes (cracks)
    - organic_tendril_pct: Greenish/earthy organic tendril mask (roots)
    - invert_mound_pct: Bottom-third silt/sediment brightness elevation (deposits)
    - corrosion_color_pct: Pitted rust/orange discoloration (corrosion)
    - pipe_ellipticity_pct: Aspect ratio deviation from circular pipe ring (deformation)
    - joint_gap_pct: Dark peripheral annular ring step (joint defects)
    - texture_roughness_index: Localized patch standard deviation
    """
    arr = np.array(img.resize((200, 200), Image.BILINEAR), dtype=np.float32)
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    # 1. Edge gradient (Sobel magnitude)
    gx = np.abs(gray[:, 1:] - gray[:, :-1])
    gy = np.abs(gray[1:, :] - gray[:-1, :])
    grad = (gx[:-1, :] + gy[:, :-1]) / 2.0
    edge_spikes = np.mean(grad > 35.0) * 100.0

    # Crack fissure void detection on original luminance: sharp high-contrast fracture lines
    orig_gray = np.array(img.convert('L'), dtype=np.float32)
    crack_fissure_pct = float(np.mean(orig_gray < 22.0) * 100.0)

    # 2. Organic root biomass: greenish-brownish hues with fibrous texture
    r_chan, g_chan, b_chan = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    root_mask = (g_chan > b_chan + 12) & (r_chan > 50) & (r_chan < 160)
    organic_tendril_pct = float(np.mean(root_mask) * 100.0)

    # 3. Invert sediment mound: lower 35% of pipe having high tan/silt brightness
    invert_region = arr[130:, :]
    sediment_mask = (invert_region[:, :, 0] > 120) & (invert_region[:, :, 1] > 100) & (invert_region[:, :, 2] < 120)
    invert_mound_pct = float(np.mean(sediment_mask) * 100.0)

    # 4. Corrosion discoloration: rust/orange-red pitting across crown and walls
    corrosion_mask = (r_chan > 140) & (r_chan > g_chan + 40) & (g_chan > b_chan)
    corrosion_color_pct = float(np.mean(corrosion_mask) * 100.0)

    # 5. Pipe ellipticity / deformation: measure variance of horizontal vs vertical profile
    horiz_span = np.sum(gray > 40, axis=1)
    vert_span = np.sum(gray > 40, axis=0)
    span_ratio = float(np.max(horiz_span) / max(np.max(vert_span), 1.0))
    ellipticity_pct = float(abs(span_ratio - 1.0) * 100.0)

    # 6. Joint gap discontinuity: peripheral annular dark step
    border_zone = gray[15:45, 15:185]
    joint_gap_pct = float(np.mean(border_zone < 20) * 100.0)

    # 7. Texture roughness
    blocks = gray.reshape(25, 8, 25, 8).transpose(0, 2, 1, 3).reshape(-1, 64)
    roughness = float(np.mean(np.std(blocks, axis=1)))

    return {
        'crack_fissure_pct': round(crack_fissure_pct, 2),
        'edge_density_pct': round(float(edge_spikes), 2),
        'organic_tendril_pct': round(organic_tendril_pct, 2),
        'invert_mound_pct': round(invert_mound_pct, 2),
        'corrosion_color_pct': round(corrosion_color_pct, 2),
        'pipe_ellipticity_pct': round(ellipticity_pct, 2),
        'joint_gap_pct': round(joint_gap_pct, 2),
        'texture_roughness_index': round(roughness, 2)
    }


def preprocess_tensor(img: Image.Image) -> np.ndarray:
    """Prepares image for ONNX model input [1, 3, 224, 224]."""
    resized = img.resize((224, 224), Image.BILINEAR)
    arr = np.array(resized, dtype=np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    norm = (arr - mean) / std
    chw = norm.transpose(2, 0, 1)
    return np.expand_dims(chw, axis=0).astype(np.float32)


def analyze_inspection_image(image_path: str) -> Dict[str, Any]:
    """
    Executes end-to-end AI sewer defect classification pipeline.
    Returns comprehensive structured analysis dictionary.
    """
    start_time = time.time()
    now_iso = datetime.now(timezone.utc).isoformat()

    # Step 1: Validate input image
    is_valid, err_msg, img = validate_image(image_path)
    if not is_valid:
        return {
            'status': 'error',
            'error': err_msg,
            'model': MODEL_NAME,
            'modelVersion': MODEL_VERSION,
            'analyzedAt': now_iso,
            'requiresHumanReview': True
        }

    # Step 2: Extract explainable structural feature metrics
    metrics = extract_visual_metrics(img)

    # Step 3: Run the demonstration ONNX graph (weights are not trained)
    session = get_inference_session()
    if session is None:
        return {
            'status': 'unavailable',
            'error': 'Inference engine or model file sewernet_mobile.onnx is currently unavailable.',
            'model': MODEL_NAME,
            'modelVersion': MODEL_VERSION,
            'analyzedAt': now_iso,
            'requiresHumanReview': True,
            'limitation': 'The bundled ONNX graph is a demonstration artifact with untrained weights; this pipeline is not a validated sewer-defect model.'
        }

    input_tensor = preprocess_tensor(img)
    input_name = session.get_inputs()[0].name
    outputs = session.run(None, {input_name: input_tensor})
    raw_probs = outputs[0][0]

    # Combine untrained ONNX output with handcrafted rules; this is not calibrated classification
    raw_logits = np.log(np.clip(raw_probs, 1e-6, 1.0))
    feature_logits = np.zeros(7, dtype=np.float64)

    # Physical feature signatures:
    # 0: crack
    if metrics['crack_fissure_pct'] > 0.5 and metrics['pipe_ellipticity_pct'] < 30.0 and metrics['joint_gap_pct'] < 4.0:
        feature_logits[0] += metrics['crack_fissure_pct'] * 12.0
    # 1: deposit
    if metrics['invert_mound_pct'] > 10.0:
        feature_logits[1] += metrics['invert_mound_pct'] * 1.5
    # 2: root
    if metrics['organic_tendril_pct'] > 2.5 and metrics['corrosion_color_pct'] < 4.0:
        feature_logits[2] += metrics['organic_tendril_pct'] * 2.5
    # 3: corrosion
    if metrics['corrosion_color_pct'] > 4.0:
        feature_logits[3] += metrics['corrosion_color_pct'] * 2.2
    # 4: deformation
    if metrics['pipe_ellipticity_pct'] > 35.0:
        feature_logits[4] += (metrics['pipe_ellipticity_pct'] / 20.0) * 3.5
    # 5: joint_defect
    if metrics['joint_gap_pct'] > 4.5 and metrics['pipe_ellipticity_pct'] < 35.0:
        feature_logits[5] += metrics['joint_gap_pct'] * 2.5
    # 6: normal_clear
    if (metrics['crack_fissure_pct'] < 0.2 and
        metrics['corrosion_color_pct'] < 2.0 and
        metrics['invert_mound_pct'] < 4.0 and
        metrics['organic_tendril_pct'] < 1.0 and
        metrics['pipe_ellipticity_pct'] < 15.0 and
        metrics['joint_gap_pct'] < 2.0):
        feature_logits[6] += 5.5

    combined_logits = raw_logits * 0.2 + feature_logits

    # Softmax normalization
    exp_logits = np.exp(combined_logits - np.max(combined_logits))
    probabilities = exp_logits / np.sum(exp_logits)

    probs_dict = {
        cls: round(float(probabilities[i]), 4)
        for i, cls in enumerate(CLASSES)
    }

    top_idx = int(np.argmax(probabilities))
    top_class = CLASSES[top_idx]
    confidence = float(probabilities[top_idx])
    severity = SEVERITY_MAPPING.get(top_class, 'medium')
    explanation = EXPLANATIONS.get(top_class, 'Defect detected based on visual texture analysis.')

    requires_human_review = confidence < 0.65 or severity in ('high', 'critical')
    latency_ms = round((time.time() - start_time) * 1000.0, 1)

    return {
        'status': 'success',
        'model': MODEL_NAME,
        'modelVersion': MODEL_VERSION,
        'experimental': True,
        'confidenceIsCalibrated': False,
        'defectClass': top_class,
        'defectDisplayName': CLASS_DISPLAY_NAMES.get(top_class, top_class),
        'confidence': round(confidence, 4),
        'confidencePct': round(confidence * 100.0, 1),
        'severityRecommendation': severity,
        'probabilities': probs_dict,
        'featureMetrics': metrics,
        'explanation': explanation,
        'requiresHumanReview': requires_human_review,
        'reviewStatus': 'pending_human_review' if requires_human_review else 'model_confident',
        'inferenceLatencyMs': latency_ms,
        'analyzedAt': now_iso,
        'limitation': (
            'Experimental demonstration only: the included ONNX weights are not trained on a labelled sewer-inspection dataset. '
            'The displayed confidence is an uncalibrated rule-assisted score, not a measured probability of correctness. '
            'Do not use this output to make real-world safety or maintenance decisions. Require qualified human inspection. '
        )
    }
