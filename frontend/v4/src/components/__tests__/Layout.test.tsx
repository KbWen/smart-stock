import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Layout from '../Layout'

const show = () => render(<MemoryRouter><Layout>content</Layout></MemoryRouter>)

describe('Layout — version', () => {
    afterEach(() => vi.unstubAllEnvs())

    it('shows no version when the build has none', () => {
        vi.stubEnv('VITE_APP_VERSION', '')
        show()
        expect(screen.queryByText(/Build/)).not.toBeInTheDocument()
    })

    it('shows the version of the build', () => {
        vi.stubEnv('VITE_APP_VERSION', '1.2.3')
        show()
        expect(screen.getByText('Build: 1.2.3')).toBeInTheDocument()
    })
})
