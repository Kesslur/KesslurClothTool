export function updatePlaybackButton(playing){
 const button=document.getElementById('play-pause');
 const label=playing?'Pause animation':'Play animation';
 button.classList.toggle('is-playing',playing);
 button.title=label;
 button.setAttribute('aria-label',label);
}
