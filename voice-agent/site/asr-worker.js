import { pipeline, env } from 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1';

env.allowLocalModels = false;

const asr = pipeline('automatic-speech-recognition', 'Xenova/whisper-tiny.en', { dtype: 'q8' });
asr.then(() => postMessage({ ready: true }), (e) => postMessage({ error: e.message }));

onmessage = async ({ data: { id, samples } }) => {
  try {
    const { text } = await (await asr)(samples);
    postMessage({ id, text });
  } catch (e) {
    postMessage({ id, error: e.message });
  }
};
