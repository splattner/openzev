import type { ComponentProps } from 'react'
import { ZevPartiesSection } from './ZevPartiesSection'

/**
 * ZEV settings → People & access (#761): who the community deals with and
 * what each of them may do in OpenZEV, on the same rows. The issuer and the
 * representative manage the ZEV through their role; landowners, contacts and
 * anyone else get access — manager or read-only — from their own row.
 */
export function ZevPeopleSection(props: ComponentProps<typeof ZevPartiesSection>) {
    return (
        <div className="page-stack issue-scope">
            <ZevPartiesSection {...props} />
        </div>
    )
}
