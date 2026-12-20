# Setup Local IP connect to Mongo. 
Không mở 0.0.0.0 chỉ mở port Mongo cho IP SA
Lưu ý: IP mạng nhà ở Việt Nam thường đổi sau mỗi lần modem khởi động lại. Nếu hôm sau mongosh không kết nối được, bạn cập nhật lại firewall bằng:
    MY_IP=$(curl -4 -s https://ifconfig.me)
    gcloud compute firewall-rules update allow-mongo-my-ip --source-ranges="${MY_IP}/32"

# Kiểm tra và lấy IP của VM
    gcloud compute instances list 

# SSH vào VM
    gcloud compute ssh glamira-mongo --zone=asia-southeast1-b

# Tắt VM: (tránh mất phí)
    gcloud compute instances stop glamira-mongo --zone=asia-southeast1-b