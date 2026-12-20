// Fullscreen background video of fresh vegetables, shown on every page
// through the layout. The video is decorative: it is muted, loops, never
// captures input, and is hidden for users who prefer reduced motion, in which
// case the page keeps its plain gradient background.
export default function BackgroundVideo() {
  return (
    <div className="bg-video" aria-hidden="true">
      <video autoPlay loop muted playsInline preload="auto">
        <source src="/background-vegetables.mp4" type="video/mp4" />
      </video>
      <div className="bg-video-overlay" />
    </div>
  );
}
