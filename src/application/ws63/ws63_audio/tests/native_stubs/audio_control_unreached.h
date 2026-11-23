/* ASan retains global callback tables. These other stages are intentionally
 * outside this helper/callback test; any execution is a test failure. */
void audio_service_session_parent_notify(uint16_t a,errcode_t b,const sle_connection_param_update_evt_t *c)
{(void)a;(void)b;(void)c;assert(0);}
void audio_service_session_parent_cancel(void){assert(0);}
void audio_service_properties_service(const ssapc_find_service_result_t *a,errcode_t b)
{(void)a;(void)b;assert(0);}
void audio_service_catalog_service(const ssapc_find_service_result_t *a,errcode_t b)
{(void)a;(void)b;assert(0);}
void audio_service_properties_discovered(uint8_t a,uint16_t b,ssapc_find_structure_result_t *c,errcode_t d)
{(void)a;(void)b;(void)c;(void)d;assert(0);}
audio_result ws63_host_stack_checkpoint(unsigned a,unsigned b)
{(void)a;(void)b;assert(0);return AUDIO_E_STATE;}
errcode_t sle_disconnect_remote_device(const sle_addr_t *a){(void)a;assert(0);return 1;}
uint8_t audio_service_session_access(uint16_t a){(void)a;assert(0);return 0;}
uint8_t audio_service_session_method(uint16_t a,int b,const uint8_t *c,uint16_t d,uint8_t *e,uint16_t *f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);return 0;}
void audio_service_session_complete(uint32_t a,uint16_t b,audio_result c,uint8_t d,const uint8_t *e,uint16_t f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);}
