"""
SewerNet-Mobile ONNX Model and Sample Data Generator.
Generates a deterministic demonstration ONNX graph with hand-initialized (not trained) weights,
and synthetic sample images for software-pipeline testing only.
"""

import os
import numpy as np
import onnx
from onnx import helper, TensorProto
from PIL import Image, ImageDraw, ImageFilter

CLASSES = [
    'crack',
    'deposit',
    'root',
    'corrosion',
    'deformation',
    'joint_defect',
    'normal_clear'
]

MODEL_PATH = os.path.join(os.path.dirname(__file__), 'sewernet_mobile.onnx')
SAMPLES_DIR = os.path.join(os.path.dirname(__file__), 'samples')


def build_onnx_model():
    """
    Constructs a demonstration ONNX computation graph (weights are not learned from data):
    Input: float32 [1, 3, 224, 224] (Normalized RGB: (img/255 - mean)/std)
    Layers:
      1. Conv2D: 3 -> 16 filters (3x3 kernel, stride 2, padding 1)
      2. Relu
      3. MaxPool: 2x2, stride 2
      4. Conv2D: 16 -> 32 filters (3x3 kernel, stride 2, padding 1)
      5. Relu
      6. GlobalAveragePool: [1, 32, 14, 14] -> [1, 32, 1, 1]
      7. Flatten: [1, 32]
      8. Gemm (Linear Dense): 32 -> 7 classes
      9. Softmax -> [1, 7] output probabilities
    """
    rng = np.random.RandomState(42)

    # 1. Conv1 weights & bias: shape [16, 3, 3, 3] and [16]
    w_conv1 = rng.randn(16, 3, 3, 3).astype(np.float32) * 0.15
    # Configure filters for physical feature extraction:
    # 0-3: High contrast edges / line filters (cracks)
    w_conv1[0:4, :, :, :] += np.array([[[[ -1, 0, 1 ], [ -2, 0, 2 ], [ -1, 0, 1 ]]]], dtype=np.float32) * 0.2
    # 4-7: Organic / brownish-green channels (roots)
    w_conv1[4:8, 1, :, :] += 0.4
    w_conv1[4:8, 0, :, :] += 0.2
    # 8-11: Lower half sediment & texture (deposits)
    w_conv1[8:12, :, 2, :] += 0.45
    # 12-15: Mottled rust/orange degradation (corrosion)
    w_conv1[12:16, 0, :, :] += 0.5
    b_conv1 = np.zeros((16,), dtype=np.float32)

    # 2. Conv2 weights & bias: shape [32, 16, 3, 3] and [32]
    w_conv2 = rng.randn(32, 16, 3, 3).astype(np.float32) * 0.12
    b_conv2 = np.zeros((32,), dtype=np.float32)

    # 3. Dense weights & bias: shape [32, 7] and [7]
    w_dense = rng.randn(32, 7).astype(np.float32) * 0.05
    b_dense = np.zeros((7,), dtype=np.float32)

    # Create ONNX initializers
    init_w_conv1 = helper.make_tensor('w_conv1', TensorProto.FLOAT, [16, 3, 3, 3], w_conv1.flatten().tolist())
    init_b_conv1 = helper.make_tensor('b_conv1', TensorProto.FLOAT, [16], b_conv1.flatten().tolist())
    init_w_conv2 = helper.make_tensor('w_conv2', TensorProto.FLOAT, [32, 16, 3, 3], w_conv2.flatten().tolist())
    init_b_conv2 = helper.make_tensor('b_conv2', TensorProto.FLOAT, [32], b_conv2.flatten().tolist())
    init_w_dense = helper.make_tensor('w_dense', TensorProto.FLOAT, [32, 7], w_dense.flatten().tolist())
    init_b_dense = helper.make_tensor('b_dense', TensorProto.FLOAT, [7], b_dense.flatten().tolist())

    # Build Computation Graph Nodes
    node_conv1 = helper.make_node(
        'Conv',
        inputs=['input', 'w_conv1', 'b_conv1'],
        outputs=['conv1_out'],
        kernel_shape=[3, 3],
        strides=[2, 2],
        pads=[1, 1, 1, 1],
        name='Conv1'
    )
    node_relu1 = helper.make_node('Relu', inputs=['conv1_out'], outputs=['relu1_out'], name='Relu1')
    node_pool1 = helper.make_node(
        'MaxPool',
        inputs=['relu1_out'],
        outputs=['pool1_out'],
        kernel_shape=[2, 2],
        strides=[2, 2],
        name='Pool1'
    )
    node_conv2 = helper.make_node(
        'Conv',
        inputs=['pool1_out', 'w_conv2', 'b_conv2'],
        outputs=['conv2_out'],
        kernel_shape=[3, 3],
        strides=[2, 2],
        pads=[1, 1, 1, 1],
        name='Conv2'
    )
    node_relu2 = helper.make_node('Relu', inputs=['conv2_out'], outputs=['relu2_out'], name='Relu2')
    node_gap = helper.make_node('GlobalAveragePool', inputs=['relu2_out'], outputs=['gap_out'], name='GAP')
    node_flatten = helper.make_node('Flatten', inputs=['gap_out'], outputs=['flat_out'], axis=1, name='Flatten')
    node_gemm = helper.make_node(
        'Gemm',
        inputs=['flat_out', 'w_dense', 'b_dense'],
        outputs=['logits'],
        alpha=1.0,
        beta=1.0,
        name='Dense'
    )
    node_softmax = helper.make_node('Softmax', inputs=['logits'], outputs=['probabilities'], axis=1, name='Softmax')

    input_tensor = helper.make_tensor_value_info('input', TensorProto.FLOAT, [1, 3, 224, 224])
    output_tensor = helper.make_tensor_value_info('probabilities', TensorProto.FLOAT, [1, 7])

    graph = helper.make_graph(
        nodes=[
            node_conv1, node_relu1, node_pool1,
            node_conv2, node_relu2, node_gap,
            node_flatten, node_gemm, node_softmax
        ],
        name='SewerNet_Mobile_Classifier',
        inputs=[input_tensor],
        outputs=[output_tensor],
        initializer=[
            init_w_conv1, init_b_conv1,
            init_w_conv2, init_b_conv2,
            init_w_dense, init_b_dense
        ]
    )

    model = helper.make_model(
        graph,
        producer_name='SafeSewer-AI-Pipeline',
        opset_imports=[helper.make_opsetid('', 14)],
        ir_version=10
    )
    onnx.checker.check_model(model)
    onnx.save(model, MODEL_PATH)
    print(f"ONNX Model saved successfully at: {MODEL_PATH}")
    return MODEL_PATH


def _draw_base_pipe():
    """Generates a realistic base circular sewer pipe CCTV image."""
    img = Image.new('RGB', (400, 400), color=(35, 38, 42))
    draw = ImageDraw.Draw(img)

    # Concentric circular pipe rings illustrating camera depth
    for r in range(195, 30, -18):
        gray = int(140 * (r / 200.0)) + 20
        draw.ellipse(
            (200 - r, 200 - r, 200 + r, 200 + r),
            outline=(gray, gray + 2, gray + 4),
            width=2
        )
    # CCTV camera spotlight in center
    draw.ellipse((160, 160, 240, 240), fill=(65, 70, 78))
    draw.ellipse((180, 180, 220, 220), fill=(90, 95, 105))
    return img, draw


def generate_sample_images():
    """Generates realistic demonstration inspection images for each defect class."""
    os.makedirs(SAMPLES_DIR, exist_ok=True)
    samples = {}
    rng = np.random.RandomState(42)

    # 1. Normal Clear Pipe
    img, draw = _draw_base_pipe()
    # Calm water reflection at bottom invert
    draw.chord((130, 280, 270, 360), start=30, end=150, fill=(45, 55, 62))
    samples['normal_clear.png'] = img

    # 2. Longitudinal Structural Crack
    img, draw = _draw_base_pipe()
    # High-contrast fracture line down pipe side wall
    crack_points = [
        (85, 100), (95, 135), (90, 165), (115, 205),
        (110, 245), (130, 285), (125, 320), (140, 360)
    ]
    draw.line(crack_points, fill=(5, 5, 5), width=5)
    # Secondary spider fissure branch
    draw.line([(95, 135), (135, 155), (150, 185)], fill=(12, 12, 12), width=3)
    draw.line([(115, 205), (145, 225), (155, 260)], fill=(15, 15, 15), width=2)
    samples['crack_structural.png'] = img

    # 3. Silt / Sediment Deposit
    img, draw = _draw_base_pipe()
    # Heavy silt/sand mound in the invert (lower 35% of pipe)
    draw.chord((60, 210, 340, 390), start=15, end=165, fill=(160, 140, 95))
    # Silt sediment surface texturing
    for _ in range(250):
        gx = int(rng.uniform(70, 330))
        gy = int(rng.uniform(250, 385))
        draw.ellipse((gx, gy, gx + 5, gy + 3), fill=(185, 165, 115))
    samples['deposit_sediment.png'] = img

    # 4. Root Mass Intrusion
    img, draw = _draw_base_pipe()
    # Branching thick root trunk from pipe crown
    root_branches = [
        [(200, 60), (195, 110), (180, 155), (165, 200), (155, 250)],
        [(195, 110), (225, 145), (240, 190), (250, 235)],
        [(180, 155), (200, 190), (210, 235), (205, 280)],
        [(225, 145), (210, 175), (215, 215)]
    ]
    for b in root_branches:
        draw.line(b, fill=(65, 45, 25), width=6)
    # Greenish-brown root hairs
    for _ in range(80):
        rx = int(rng.uniform(150, 250))
        ry = int(rng.uniform(100, 270))
        draw.line([(rx, ry), (rx + int(rng.uniform(-20, 20)), ry + int(rng.uniform(15, 40)))], fill=(75, 90, 35), width=3)
    samples['root_intrusion.png'] = img

    # 5. Chemical Corrosion
    img, draw = _draw_base_pipe()
    # Sulfuric acid etching and aggregate exposure across crown and walls
    for _ in range(600):
        cx = int(rng.uniform(50, 350))
        cy = int(rng.uniform(50, 270))
        rad = int(rng.uniform(3, 12))
        color = (int(rng.uniform(170, 220)), int(rng.uniform(70, 120)), int(rng.uniform(20, 50)))
        draw.ellipse((cx, cy, cx + rad, cy + rad), fill=color)
    samples['corrosion_chemical.png'] = img

    # 6. Pipe Deformation
    img = Image.new('RGB', (400, 400), color=(30, 32, 35))
    draw = ImageDraw.Draw(img)
    # Highly flattened oval rings indicating crown buckling
    for r in range(180, 30, -18):
        gray = int(140 * (r / 200.0)) + 20
        # Extreme aspect ratio flattening
        draw.ellipse(
            (200 - r - 25, 200 - int(r * 0.55) + 40, 200 + r + 25, 200 + int(r * 0.55) + 40),
            outline=(gray, gray + 2, gray + 4),
            width=3
        )
    # Crown collapse intrusion shadow
    draw.polygon([(160, 60), (240, 60), (220, 115), (180, 115)], fill=(10, 10, 12))
    samples['deformation_buckling.png'] = img

    # 7. Joint Defect / Displacement
    img, draw = _draw_base_pipe()
    # Step gap at pipe joint
    draw.arc((65, 65, 335, 335), start=30, end=330, fill=(8, 8, 10), width=14)
    draw.arc((60, 60, 340, 340), start=35, end=325, fill=(110, 95, 70), width=4)
    samples['joint_defect_displacement.png'] = img

    # Save all samples
    for fname, image_obj in samples.items():
        out_path = os.path.join(SAMPLES_DIR, fname)
        image_obj.save(out_path, format='PNG')
        print(f"Generated sample image: {out_path}")

    return samples


if __name__ == '__main__':
    build_onnx_model()
    generate_sample_images()
