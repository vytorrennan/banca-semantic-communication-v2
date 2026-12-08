<img src="assets/icon.svg" width="64" height="64" alt="">

# semcom: semantic communication as a drop-in bit pipe

`semcom` replaces the source-coding + channel-coding layers of a link. Applications keep
sending the same payloads (bytes, text, JSON, images, audio) and receive them back
unchanged, but every message goes over the air in far fewer, far better protected bits.

It combines two ideas:

1. **Semantic source models learned from the application's own traffic.** A
   context-mixing model (C core, integer-exact on every platform) learns the
   statistics, structure and vocabulary of the messages an app actually sends; JSON
   gets a learned schema plus per-field modeling; images and audio are coded to
   exactly the fidelity the application's quality contract requires. The learned
   prior is exported as a compact shared state, provisioned once per link.
2. **Robust physical-layer coding that spends the saved bits on protection.**
   CRC-aided polar codes with successive-cancellation list decoding, Gaussian-
   approximation construction and exact rate matching to any length (no fixed-size
   block padding, no per-message header), interleaving across the whole message and
   optional spreading across several physical blocks so that a lost or faded block
   is an erasure the code repairs.

At the same air time, a message that is 3-13x smaller can use a code 3-13x more
redundant, which is several dB more noise tolerance on every channel.

## Use

```python
from semcom import Link

link = Link.train(example_messages)          # learn the prior from app traffic
peer = Link.restore(link.export())           # the receiving end, from exported state only
blocks = link.send(b'{"temp": 21.5, "id": 7}')   # coded bits per physical block (to the modem)
payload = peer.receive(llr_blocks)           # identical bytes, or None (CRC/semantic reject)
link.adapt(rate=0.25, bits_per_symbol=4)     # link adaptation from channel feedback
```

`send` is byte-transparent: for raw bytes every applicable learned model is tried
and only models whose round trip reproduces the input byte for byte are eligible.
Pretty-printed JSON, arbitrary binary and unseen formats all pass through unchanged.

## Layout

| Path | Contents |
|---|---|
| `semcom/_native/semcore.c` | arithmetic coder, context-mixing model, polar construction/encoder/SCL decoder, coefficient coder |
| `semcom/model.py` | learned byte model and its exported state |
| `semcom/sources.py` | text, bytes, structured (JSON), audio and image sources |
| `semcom/audio.py`, `semcom/image.py` | contract-aware media coding |
| `semcom/phy.py` | rate matching, segmentation, CRC, interleaving, multi-block diversity |
| `semcom/api.py` | drop-in application interface |
| `semcom/sembench_adapter.py` | adapter for the `sembench` evaluator |
| `tools/` | protocol generator and parallel development runner |

## Evaluation

See [RESULTS.md](RESULTS.md) for the evaluation against the conventional 5G-class
baselines in `semantic-communication-evaluation`.

```sh
EVAL=/path/to/semantic-communication-evaluation
$EVAL/.venv/bin/python -m pytest tests -q
$EVAL/.venv/bin/python tools/make_protocol.py --modality text --quick --output configs/dev-text.json
$EVAL/.venv/bin/python tools/devrun.py run --config configs/dev-text.json \
  --train $EVAL/data/sms/splits/train.jsonl --data $EVAL/data/sms/splits/development.jsonl \
  --track text --output runs/text --limit 150
$EVAL/.venv/bin/python tools/devrun.py analyze --output runs/text
```
