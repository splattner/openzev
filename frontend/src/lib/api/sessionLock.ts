// Only the transport that may set cookies is serialized. An interceptor
// processing a 401 must release the lock before attempting refresh.
const lockName = 'openzev-session'
export const writerTimeout = 15_000

function openDatabase(signal: AbortSignal): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open(lockName, 1)
        request.onupgradeneeded = () => request.result.createObjectStore('writers')
        request.onerror = () => reject(request.error)
        request.onsuccess = () => {
            if (signal.aborted) request.result.close()
            else resolve(request.result)
        }
        signal.addEventListener('abort', () => reject(signal.reason), { once: true })
    })
}

// Read-write transactions on one store run sequentially across tabs. Store
// only a timestamp. A closed tab cannot hold up the next writer forever.
function changeLease(db: IDBDatabase, signal: AbortSignal, release?: number): Promise<number> {
    return new Promise((resolve, reject) => {
        signal.throwIfAborted()
        const tx = db.transaction('writers', 'readwrite')
        const cancel = () => {
            reject(signal.reason)
            try { tx.abort() } catch { /* Already committing. The lease will expire. */ }
        }
        signal.addEventListener('abort', cancel, { once: true })
        const store = tx.objectStore('writers')
        const read = store.get(lockName)
        let lease = 0
        read.onsuccess = () => {
            const now = Date.now()
            if (release !== undefined) {
                if (read.result === release) store.delete(lockName)
            } else if (!read.result || read.result <= now) {
                lease = now + 2 * writerTimeout
                store.put(lease, lockName)
            }
        }
        tx.oncomplete = () => {
            signal.removeEventListener('abort', cancel)
            resolve(lease)
        }
        tx.onabort = () => {
            signal.removeEventListener('abort', cancel)
            reject(tx.error)
        }
    })
}

export async function withSessionLock<T>(send: () => Promise<T>): Promise<T> {
    const controller = new AbortController()
    const { signal } = controller
    const timer = setTimeout(() => controller.abort(), writerTimeout)
    try {
        if (typeof navigator !== 'undefined' && navigator.locks) {
            return await navigator.locks.request(lockName, { signal }, send)
        }
        // Private contexts can disable all shared storage. The server still
        // rejects conflicting generations and mismatched page identities.
        if (typeof indexedDB === 'undefined') return await send()
        const db = await openDatabase(signal).catch(() => null)
        signal.throwIfAborted()
        if (!db) return await send()
        let lease = 0
        try {
            while (!lease && !signal.aborted) {
                lease = await changeLease(db, signal)
                if (!lease) await new Promise(resolve => setTimeout(resolve, 75))
            }
            signal.throwIfAborted()
            return await send()
        } finally {
            if (lease) {
                // A slow transport may outlast the acquisition timer.
                const release = new AbortController()
                const timeout = setTimeout(() => release.abort(), 2000)
                await changeLease(db, release.signal, lease).catch(() => undefined)
                clearTimeout(timeout)
            }
            db.close()
        }
    } finally {
        clearTimeout(timer)
    }
}
