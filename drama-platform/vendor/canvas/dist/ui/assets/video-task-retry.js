function delay(milliseconds, signal) {
    return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
            signal?.removeEventListener("abort", abort);
            resolve();
        }, milliseconds);
        function abort() {
            clearTimeout(timer);
            reject(signal.reason);
        }
        if (signal?.aborted) {
            abort();
        } else {
            signal?.addEventListener("abort", abort, { once: true });
        }
    });
}

export async function retryTaskRead(read, signal) {
    const backoff = [1000, 2000, 4000, 8000];
    for (const milliseconds of backoff) {
        signal?.throwIfAborted();
        try {
            return await read();
        } catch (error) {
            if (error?.code !== "MODEL_UNAVAILABLE") {
                throw error;
            }
            await delay(milliseconds, signal);
        }
    }
    signal?.throwIfAborted();
    return read();
}
