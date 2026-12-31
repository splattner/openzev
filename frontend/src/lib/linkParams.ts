/** A missing or repeated value is never an unambiguous link target. */
export function singleParam(params: URLSearchParams, key: string) {
    const values = params.getAll(key)
    return values.length === 1 ? values[0] : null
}
