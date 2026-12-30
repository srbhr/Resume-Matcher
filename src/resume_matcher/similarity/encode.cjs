// A single session handles all unique sequences in this comparison. No server.
process.env.ORT_DISABLE_TELEMETRY = '1'
const ort = require('onnxruntime-node')
const fs = require('node:fs')

async function encode() {
  const sequences = JSON.parse(fs.readFileSync(0, 'utf8'))
  const session = await ort.InferenceSession.create(process.argv[2], {
    executionProviders: ['cpu'],
    intraOpNumThreads: 4,
    interOpNumThreads: 1,
  })
  try {
    // Single-sequence runs preserve the original unpadded inputs and rounding.
    const output = []
    for (const ids of sequences) {
      const shape = [1, ids.length]
      const inputs = {
        input_ids: new ort.Tensor('int64', BigInt64Array.from(ids, BigInt), shape),
        attention_mask: new ort.Tensor('int64', new BigInt64Array(ids.length).fill(1n), shape),
        token_type_ids: new ort.Tensor('int64', new BigInt64Array(ids.length), shape),
      }
      const { last_hidden_state: hidden } = await session.run(inputs)
      const cls = hidden.data.slice(0, hidden.dims[2])
      output.push(Buffer.from(cls.buffer))
      hidden.dispose()
    }
    process.stdout.write(Buffer.concat(output))
  } finally {
    await session.release()
  }
}

encode().catch(() => {
  console.error('Local ONNX inference failed.')
  process.exitCode = 1
})
