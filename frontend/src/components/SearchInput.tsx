import type { ComponentProps } from 'react'
import { SearchIcon } from './IconSvg'

export function SearchInput(props: Omit<ComponentProps<'input'>, 'type'>) {
    return (
        <span className="search-input" data-placeholder={props.placeholder}>
            <SearchIcon />
            <input {...props} type="search" />
        </span>
    )
}
