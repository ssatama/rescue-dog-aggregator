const nextJest = require('next/jest')

const createJestConfig = nextJest({
  dir: './',
})

// Add any custom config to be passed to Jest
const customJestConfig = {
  setupFilesAfterEnv: ['<rootDir>/jest.setup.js'],
  testEnvironment: 'jsdom',
  moduleFileExtensions: ['ts', 'tsx', 'js', 'jsx'],
  moduleNameMapper: {
    // Handle module aliases
    '^@/(.*)$': '<rootDir>/src/$1',

    // Handle static assets
    '\\.(jpg|jpeg|png|gif|svg)$': '<rootDir>/src/__mocks__/fileMock.js',

    // Mock MDX packages
    '^next-mdx-remote/rsc$': '<rootDir>/src/__mocks__/next-mdx-remote/rsc.tsx',
    '^remark-gfm$': '<rootDir>/src/__mocks__/remark-gfm.ts',
    '^rehype-slug$': '<rootDir>/src/__mocks__/rehype-slug.ts',
    '^rehype-autolink-headings$': '<rootDir>/src/__mocks__/rehype-autolink-headings.ts',
    '^rehype-highlight$': '<rootDir>/src/__mocks__/rehype-highlight.ts'
  },
  transformIgnorePatterns: [
    'node_modules/(?!(@vercel/analytics|@vercel/speed-insights|react-error-boundary|next-mdx-remote|remark-gfm|rehype-slug|rehype-autolink-headings|rehype-highlight)/)'
  ],
  testPathIgnorePatterns: [
    '<rootDir>/node_modules/',
    '<rootDir>/.next/'
  ]
}

// ESM-only packages in node_modules that tests load. next/jest always ignores
// node_modules for transforms and only lets custom config add patterns, so
// exempt these from every ignore pattern once it has resolved. magic-string
// 1.x comes in via @sentry/nextjs, which next.config.js requires.
const ESM_ONLY = /[\\/]node_modules[\\/]\.pnpm[\\/]magic-string@/.source

module.exports = async () => {
  const config = await createJestConfig(customJestConfig)()
  config.transformIgnorePatterns = config.transformIgnorePatterns.map(
    (pattern) => `^(?!.*${ESM_ONLY}).*(?:${pattern})`
  )
  return config
}