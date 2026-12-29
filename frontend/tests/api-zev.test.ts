import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  downloadParticipantContractPdf,
  fetchMeteringPointAssignments,
  fetchMeteringPoints,
  fetchParticipants,
  updateMeteringPoint,
  updateMeteringPointStatus,
} from '../src/lib/api/zev'
import { api } from '../src/lib/api/client'
import { exportZevArchive } from '../src/lib/api/zevTransfer'

describe('zev api module', () => {
  let apiMock: MockAdapter

  beforeEach(() => {
    apiMock = new MockAdapter(api)
  })

  afterEach(() => {
    apiMock.restore()
    vi.restoreAllMocks()
  })

  it('keeps the English detail from legacy ZIP errors', async () => {
    const body = { detail: 'Invalid section.' }
    const data = new Blob([JSON.stringify(body)], { type: 'application/json' })
    vi.spyOn(api, 'get').mockRejectedValueOnce({ isAxiosError: true, response: { data } })
    await expect(exportZevArchive('zev-1', ['participants'])).rejects.toMatchObject({ response: { data: body } })
  })

  it('fetches the participants of one community', async () => {
    apiMock.onGet('/zev/participants/').reply((config) => {
      expect(config.params).toEqual({ zev_id: 'zev-1' })
      return [200, { count: 1, next: null, previous: null, results: [{ id: 'p-1' }] }]
    })

    expect(await fetchParticipants('zev-1')).toEqual([{ id: 'p-1' }])
  })

  it('fetches the metering point assignments of one community', async () => {
    apiMock.onGet('/zev/metering-point-assignments/').reply((config) => {
      expect(config.params).toEqual({ zev_id: 'zev-1' })
      return [200, { count: 0, next: null, previous: null, results: [] }]
    })

    const result = await fetchMeteringPointAssignments({ zev_id: 'zev-1' })
    expect(result).toEqual([])
  })

  it('fetches metering point assignments with metering_point filter', async () => {
    apiMock.onGet('/zev/metering-point-assignments/').reply((config) => {
      expect(config.params).toEqual({ metering_point: 'mp-1' })
      return [200, { count: 1, next: null, previous: null, results: [{ id: 'a-1' }] }]
    })

    const result = await fetchMeteringPointAssignments({ metering_point: 'mp-1' })
    expect(result).toEqual([{ id: 'a-1' }])
  })

  it('fetches metering points without a zev filter by default', async () => {
    apiMock.onGet('/zev/metering-points/').reply((config) => {
      expect(config.params).toEqual({})
      return [200, { count: 0, next: null, previous: null, results: [] }]
    })

    const result = await fetchMeteringPoints()
    expect(result).toEqual([])
  })

  it('fetches metering points scoped to a zev when given one (#640)', async () => {
    apiMock.onGet('/zev/metering-points/').reply((config) => {
      expect(config.params).toEqual({ zev_id: 'zev-1' })
      return [200, { count: 1, next: null, previous: null, results: [{ id: 'mp-1' }] }]
    })

    const result = await fetchMeteringPoints('zev-1')
    expect(result).toEqual([{ id: 'mp-1' }])
  })

  it('limits a status-only PATCH to the selected ZEV without moving the point', async () => {
    apiMock.onPatch('/zev/metering-points/mp-1/').reply(200, { id: 'mp-1', is_active: false })
    await updateMeteringPointStatus('mp-1', 'zev-1', false)
    expect(apiMock.history.patch).toHaveLength(1)
    expect(apiMock.history.patch[0].params).toEqual({ zev_id: 'zev-1' })
    expect(JSON.parse(apiMock.history.patch[0].data)).toEqual({ is_active: false })
  })

  it('refreshes expired credentials without replaying a bulk status PATCH', async () => {
    apiMock.onPatch('/zev/metering-points/mp-1/').replyOnce(401).onPatch().reply(200)
    apiMock.onPost('/auth/token/refresh/').reply(200)
    await expect(updateMeteringPointStatus('mp-1', 'zev-1', true)).rejects.toMatchObject({ response: { status: 401 } })
    expect(apiMock.history.patch).toHaveLength(1)
    expect(apiMock.history.post).toHaveLength(1)
    await updateMeteringPointStatus('mp-2', 'zev-1', true)
    expect(apiMock.history.patch.map(request => request.url)).toEqual(['/zev/metering-points/mp-1/', '/zev/metering-points/mp-2/'])
  })

  it('retains normal authentication retries for the individual point editor', async () => {
    apiMock.onPatch('/zev/metering-points/mp-1/').replyOnce(401).onPatch().reply(200, { id: 'mp-1' })
    apiMock.onPost('/auth/token/refresh/').reply(200)
    await expect(updateMeteringPoint('mp-1', { location_description: 'Garden' })).resolves.toEqual({ id: 'mp-1' })
    expect(apiMock.history.patch).toHaveLength(2)
  })

  it('downloads participant contract and revokes generated object URL', async () => {
    const blob = new Blob(['pdf-data'], { type: 'application/pdf' })
    // POST, not GET: issuing the contract is a write, so it must stay under
    // CSRF protection (see #448).
    const postSpy = vi.spyOn(api, 'post').mockResolvedValue({ data: blob } as any)
    const objectUrl = 'blob:contract-url'

    const createUrlSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue(objectUrl)
    const revokeUrlSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    const appendSpy = vi.spyOn(document.body, 'appendChild')
    const removeSpy = vi.spyOn(document.body, 'removeChild')
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    await downloadParticipantContractPdf('participant-1', 'contract.pdf')

    expect(postSpy).toHaveBeenCalledWith('/zev/participants/participant-1/contract-pdf/', null, { responseType: 'blob' })
    expect(createUrlSpy).toHaveBeenCalledWith(blob)
    expect(appendSpy).toHaveBeenCalledTimes(1)
    expect(clickSpy).toHaveBeenCalledTimes(1)
    expect(removeSpy).toHaveBeenCalledTimes(1)
    expect(revokeUrlSpy).toHaveBeenCalledWith(objectUrl)
  })
})
