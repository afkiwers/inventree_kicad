export function getFeature({ serverContext }) {
    const url = new URL(serverContext.url, window.location.origin);
    if (serverContext.category) {
        url.searchParams.set('category', serverContext.category);
    }
    window.location.assign(url);
}
