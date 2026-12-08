import {onUnmounted,ref} from 'vue';
// True on wide screens: the ad can sit beside the page heading instead of
// pushing the course/term filters or start buttons below the fold.
export function useWide(query='(min-width: 992px)'){
 const media=typeof window!=='undefined'&&window.matchMedia?window.matchMedia(query):null;
 const wide=ref(Boolean(media?.matches));
 const update=e=>{wide.value=e.matches};
 media?.addEventListener?.('change',update);
 onUnmounted(()=>media?.removeEventListener?.('change',update));
 return wide;
}
