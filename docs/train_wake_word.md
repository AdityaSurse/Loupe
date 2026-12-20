# Training a Custom `"hey loupe"` Wake Word

Loupe ships with openWakeWord's built-in **`hey_jarvis`** model as a placeholder so the wake loop works out of the box. Follow this guide to train your own **`hey_loupe.onnx`** model and drop it straight into Loupe.

## 1. Prerequisites

Train on a machine with a GPU (Google Colab T4 works well) or an Apple Silicon Mac:

- Python 3.11+
- `openwakeword` training dependencies (`torch`, `torchaudio`, `piper-sample-generator`, `audiomentations`, `onnx`)
- Background noise / room impulse response datasets (openWakeWord's notebook downloads them automatically)

## 2. Generate Synthetic Training Data

openWakeWord works reliably when trained with thousands of varied synthetic utterances of the target phrase plus realistic negative speech and noise:

1. Clone the official training repository:

   ```bash
   git clone https://github.com/dscripka/openWakeWord.git
   cd openWakeWord
   ```

2. Open the automated notebook `notebooks/automatic_model_training.ipynb` (recommended — runs cleanly on Colab).
3. Configure the target phrase and parameters:

   ```yaml
   model_name: "hey_loupe"
   target_phrase:
     - "hey loupe"
   custom_negative_phrases:
     - "hey loop"
     - "hey luke"
     - "hey you"
   n_samples: 10000
   n_samples_val: 2000
   ```

   Including phonetic look-alikes like `"hey loop"` and `"hey luke"` sharply reduces false wakes.

4. Add **20–50 real recordings** of your own voice saying `"hey loupe"` (16 kHz mono WAV) to improve accuracy in your exact room and microphone setup.

## 3. Train and Export to ONNX

Run the training pipeline until validation shows low false-reject rate and near-zero false accepts per hour:

```bash
python openwakeword/train.py --training_config hey_loupe.yaml --generate_clips
python openwakeword/train.py --training_config hey_loupe.yaml --augment_clips
python openwakeword/train.py --training_config hey_loupe.yaml --train_model
```

The exported model will be written to:

```text
output/hey_loupe.onnx
```

## 4. Wire It Into Loupe

1. Move the ONNX file into Loupe's gitignored `models/` directory:

   ```bash
   mkdir -p models
   mv output/hey_loupe.onnx models/hey_loupe.onnx
   ```

2. Point Loupe to the custom model via `.env`:

   ```dotenv
   WAKE_MODEL_PATH=/Users/<you>/Documents/loupe/models/hey_loupe.onnx
   ```

   Or via `~/.loupe/config.toml`:

   ```toml
   wake_model_path = "/Users/<you>/Documents/loupe/models/hey_loupe.onnx"
   ```

3. Restart Loupe and test detection live:

   ```bash
   loupe run
   ```

## 5. Tuning Thresholds

- **Too many false wakes?** Raise `--threshold` (e.g. `0.6` or `0.65`) or add more confusing negative phrases and retrain.
- **Missing your voice?** Lower `--threshold` slightly (e.g. `0.4`) or mix more real recordings of your mic into the positive set.
