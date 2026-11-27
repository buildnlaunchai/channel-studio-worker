// A frames library's PNGs are imported by libraries.generated.ts; Remotion's
// bundler turns each import into the file's URL (webpack asset/resource).
declare module '*.png' {
    const url: string;
    export default url;
}
