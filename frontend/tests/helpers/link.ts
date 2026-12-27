import { createElement, type ComponentType } from 'react'
import { LinkEntry } from '../../src/components/LinkEntry'

export function linkPage(Page: ComponentType, field: 's' | 'token') {
    return createElement(LinkEntry, { field, children: createElement(Page) })
}
