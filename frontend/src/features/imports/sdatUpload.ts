import { sha256 } from '@noble/hashes/sha2.js'
import { bytesToHex } from '@noble/hashes/utils.js'
import { reserveSdatUpload, sdatAction, sendSdatChunk } from '../../lib/api/sdatIntakes'
import type { SdatIntake, SdatReservation } from '../../types/api'

const readLimit = 4 * 1024 * 1024

export class UploadMismatch extends Error {}
export class UploadSizeError extends Error {}

export async function fileDigest(file: Blob, signal: AbortSignal) {
    const hash = sha256.create()
    for (let offset = 0; offset < file.size; offset += readLimit) {
        signal.throwIfAborted()
        const bytes = await file.slice(offset, offset + readLimit).arrayBuffer()
        hash.update(new Uint8Array(bytes))
    }
    signal.throwIfAborted()
    return bytesToHex(hash.digest())
}

export async function uploadSdat(
    file: File,
    target: Omit<SdatReservation, 'sha256' | 'length'> | SdatIntake,
    signal: AbortSignal,
    progress: (item: SdatIntake) => void,
) {
    if (!file.size || file.size > 500_000_000) throw new UploadSizeError()
    const prefix = new Uint8Array(await file.slice(0, 2).arrayBuffer())
    if (prefix[0] === 0x1f && prefix[1] === 0x8b && file.size > 50_000_000) throw new UploadSizeError()
    const digest = await fileDigest(file, signal)
    const item = 'id' in target ? target : await reserveSdatUpload({ ...target, length: file.size, sha256: digest }, signal)
    if (item.length !== file.size || ('id' in target && item.upload_sha256 !== digest)) throw new UploadMismatch()
    let current = item
    progress(current)
    while (current.offset < file.size) {
        signal.throwIfAborted()
        const limit = Math.min(readLimit, current.chunk_limit)
        if (!current.actions.includes('chunks') || !(limit > 0) || current.offset < 0) throw new Error()
        const chunk = await file.slice(current.offset, current.offset + limit).arrayBuffer()
        signal.throwIfAborted()
        const next = await sendSdatChunk(current, chunk, bytesToHex(sha256(new Uint8Array(chunk))), signal)
        if (!chunk.byteLength || next.id !== item.id || next.offset !== current.offset + chunk.byteLength) throw new Error()
        current = next
        progress(current)
    }
    signal.throwIfAborted()
    if (!current.actions.includes('complete')) throw new Error()
    return sdatAction(item.id, 'complete', signal)
}
